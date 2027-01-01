"""The sign-in to a web storage that rclone runs, question by question (D-264, D-772).

rclone v1.76.0 configures a remote through «config/create», which gives back a question instead of
asking it in a terminal when «nonInteractive» is set. The following steps make one sign-in:

1. PACHA creates a trial remote with the organisation's client. rclone asks whether this computer
   has a browser, its question «config_is_local».
2. PACHA answers yes in a background job, and rclone waits at a page of its own, whose address
   «config/oauthstatus» gives. That page leads to the storage's consent page.
3. PACHA opens the page in the person's browser and looks at the job until it ends.
4. rclone writes the token into the trial remote, or the job ends with the storage's refusal.

The page and the job end with the rclone that runs them. When that rclone ends, the daemon starts
another one for the next question, and the sign-in fails as it does when rclone does not answer:
the person starts it again (D-1114).

The trial remote goes at the end, whatever happened, so a refused sign-in never replaces a remote
that works (UC-46 E9). rclone's questions after the token, such as the kind of OneDrive, stay
unanswered: ``WebAccounts`` gives those settings itself.

rclone's words about a failure come from the exchange of the token, so no error here repeats them
(QA-0). ``StorageRefusalError`` carries the storage's code alone, and ``WebAccounts`` says what each
code means for the person.
"""

import contextlib
import re
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Final

from pydantic import BaseModel, ValidationError

from pacha.synchronisation.adapters.browser import Browser
from pacha.synchronisation.adapters.rclone_replies import (
    JobStatus,
    RcloneQuestion,
    SignInPage,
    StartedJob,
)
from pacha.synchronisation.adapters.store_changes import RcloneCalls
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    SignInRefusedError,
    Stopwatch,
)

TRIAL_REMOTE: Final = "pacha-sign-in"
"""The remote that lasts as long as one sign-in; the core signs in one person at a time."""

SIGN_IN_SECONDS: Final = 240.0
"""How long a sign-in waits for the person, four minutes.

The core runs one call at a time, so a page that she forgot must end. The window's own request
gives up after five minutes, and she then would never read why the sign-in ended."""

_LOOK_SECONDS: Final = 0.5
_HAS_BROWSER: Final = "config_is_local"
_NO_TERMINAL: Final = {"nonInteractive": True}
# rclone v1.76.0 ends a sign-in with these words after «config/oauthstop».
_STOPPED: Final = "oauth authentication was cancelled"
# rclone v1.76.0 writes the code of the token service in quotes, and the code of the storage's page
# without them. PACHA takes letters, digits and «_» alone, so no address and no token passes as a
# code (QA-0).
_CODE_IN_WORDS: Final = re.compile(r'(?:oauth2: "|by remote server: )([A-Za-z0-9_]+)["\n:]')


class StorageRefusalError(CloudStoreError):
    """The storage refused a sign-in and named its reason with a code.

    Attributes:
        code: The storage's code, such as «invalid_client», which holds no secret (QA-0).
    """

    def __init__(self, code: str) -> None:
        """Name the refusal by its code.

        Args:
            code: The storage's code.
        """
        super().__init__(f"the storage refused the sign-in with {code}")
        self.code = code


class SignInUnansweredError(SignInRefusedError):
    """The storage's page sent no answer: the person left it open, or the sign-in was stopped.

    Google also keeps the person on its page when the organisation's client is full, so PACHA
    cannot tell which of these happened (UC-44 E14).
    """


class RcloneSignIn:
    """Signs a person in through rclone and her browser, on a remote that lasts one with block."""

    def __init__(
        self,
        control: RcloneCalls,
        browser: Browser,
        stopwatch: Stopwatch,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        """Sign in through a running rclone.

        Args:
            control: The running rclone's remote control.
            browser: The person's browser.
            stopwatch: The counter that ends a sign-in which nobody finishes.
            pause: Waits for the seconds given between two looks at the sign-in.
        """
        self._control = control
        self._browser = browser
        self._stopwatch = stopwatch
        self._pause = pause

    @contextlib.contextmanager
    def trial(
        self, remote_type: str, settings: Mapping[str, str], blocks: frozenset[str]
    ) -> Iterator[str]:
        """Sign the person in, and keep the token on a trial remote until the with block ends.

        Args:
            remote_type: rclone's name of the storage's kind, such as «drive».
            settings: The remote's settings, with the organisation's client.
            blocks: The codes with which the storage says that an administrator blocks the access.

        Yields:
            The trial remote's name, whose configuration holds the token.

        Raises:
            StorageRefusalError: When the storage's page or its token service refuses the sign-in
                with a code, as for a person who declines or a client that the storage does not
                accept.
            SignInUnansweredError: When the person leaves the page open for ``SIGN_IN_SECONDS``, or
                the sign-in is stopped.
            CloudStoreError: When rclone or the storage did not answer, rclone ended before the
                person finished, the storage names no code, or this computer has no browser.
        """
        try:
            self._sign_in(remote_type, settings, blocks)
            yield TRIAL_REMOTE
        finally:
            # An rclone that stopped answering keeps the trial until the next sign-in replaces it,
            # and the reason why the sign-in ended matters more to the caller.
            with contextlib.suppress(CloudStoreError):
                self._control.call("config/delete", {"name": TRIAL_REMOTE})

    def _sign_in(
        self, remote_type: str, settings: Mapping[str, str], blocks: frozenset[str]
    ) -> None:
        job = self._start(remote_type, settings)
        try:
            ended = self._wait_for_person(job)
        except BaseException:
            # rclone keeps its page, and the one port that the page has, until somebody stops it.
            stop_open_sign_in(self._control)
            raise
        if not ended.success:
            raise _refusal_of(ended.error, blocks)

    def _start(self, remote_type: str, settings: Mapping[str, str]) -> StartedJob:
        """Create the trial remote and answer that this computer has a browser."""
        remote = {"name": TRIAL_REMOTE, "type": remote_type}
        question = self._ask(
            RcloneQuestion,
            "config/create",
            {**remote, "parameters": dict(settings), "opt": _NO_TERMINAL},
        )
        if question.option is None or question.option.name != _HAS_BROWSER:
            message = f"rclone asked another question than {_HAS_BROWSER} at the sign-in"
            raise CloudStoreError(message)
        answer = {
            **remote,
            # rclone's own opening of the page would start the browser in PACHA's data folder. A
            # name that starts with «config_» reaches this question only and is never stored.
            "parameters": {"config_auth_no_browser": "true"},
            "opt": {**_NO_TERMINAL, "continue": True, "state": question.state, "result": "true"},
            "_async": True,
        }
        return self._ask(StartedJob, "config/create", answer)

    def _wait_for_person(self, job: StartedJob) -> JobStatus:
        """Open the page once rclone has it, then look at the job until it ends."""
        deadline = self._stopwatch.seconds() + SIGN_IN_SECONDS
        opened = False
        while not (status := self._status_of(job)).finished:
            if self._stopwatch.seconds() >= deadline:
                message = "the person left the storage's sign-in page open"
                raise SignInUnansweredError(message)
            opened = opened or self._open_page()
            self._pause(_LOOK_SECONDS)
        return status

    def _status_of(self, job: StartedJob) -> JobStatus:
        """Look at the job, and fail when the rclone that ran it has ended."""
        status = self._ask(JobStatus, "job/status", {"jobid": job.job})
        if status.rclone_run != job.rclone_run:
            # Another command of the new rclone may carry the number of the sign-in, and its end
            # would count as the person's answer.
            message = "rclone ended while the person signed in, and its page ended with it"
            raise CloudStoreUnreachableError(message)
        return status

    def _open_page(self) -> bool:
        """Show the page to the person; False while rclone still prepares it."""
        page = self._ask(SignInPage, "config/oauthstatus", {})
        if page.address is None:
            return False
        self._browser.open(page.address)
        return True

    def _ask[Reply: BaseModel](
        self, form: type[Reply], command: str, params: Mapping[str, object]
    ) -> Reply:
        """Run a command of rclone and read its answer in the documented form."""
        try:
            return form.model_validate(self._control.call(command, params))
        except ValidationError as error:
            message = f"rclone answered {command} in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error


def stop_open_sign_in(control: RcloneCalls) -> None:
    """End the sign-in whose page is still open, if there is one, so its wait ends too.

    rclone's page has one fixed port on the computer. A core that ended without closing the page
    could leave rclone behind on that port, and no later sign-in could open its own.

    Args:
        control: The running rclone's remote control.
    """
    # rclone reports a failure when no sign-in is open, which is what this call wants.
    with contextlib.suppress(CloudStoreError):
        control.call("config/oauthstop", {})


def code_among(codes: frozenset[str], words: str) -> str | None:
    """Find one of a storage's documented codes in its words.

    Args:
        codes: The codes to look for.
        words: The storage's words, as rclone or the storage's API passes them on.

    Returns:
        The code; None when the words hold none of them.
    """
    return next((code for code in sorted(codes) if code in words), None)


def _refusal_of(reply: str, blocks: frozenset[str]) -> Exception:
    """Give the error for the words with which rclone ended a sign-in that gave no token.

    An administrator's block comes first, since Microsoft writes its code in the description that
    follows «access_denied».
    """
    if block := code_among(blocks, reply):
        return StorageRefusalError(block)
    if named := _CODE_IN_WORDS.search(reply):
        return StorageRefusalError(named[1])
    if _STOPPED in reply:
        return SignInUnansweredError("the sign-in was stopped before the person finished it")
    message = "the storage gave no token at the sign-in, for a reason that names no code"
    return CloudStoreError(message)
