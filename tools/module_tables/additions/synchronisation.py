"""The columns and tables that Synchronisation and membership keeps beyond its class diagrams.

Entries follow the sorted order of their tables' names, and a second addition of one table
follows the first, since its columns follow the first's.
"""

from typing import Final

from tools.module_tables.additions.shared import Addition, flag, optional, required

_EXCHANGE: Final = (
    "task S2 under D-1114: the design leaves to the code the files the exchange received and "
    "the arrival of each record (D-583, D-694)"
)

_WEIGHTS: Final = (
    "task S15 under D-1114: S6 of D-1061 keeps a model's weights in the shared folder, and the "
    "design leaves to the code which weights a computer holds and what the cloud store lists"
)

_BUNDLES: Final = (
    "task S11 under D-1114: a file counts by a weekly bundle only once its Bundle record counts "
    "(D-370, D-596), and the design leaves to the code which record delivered each file"
)

_LISTING: Final = (
    "task S2-LIST under D-1114: each exchange asks the store only for the record files changed "
    "since this computer's last listing, from the storage's list of changes (UC-10 main.2)"
)

_ANSWER_COPIES: Final = (
    "task S12-COPY under D-1114: signed copies move a field's earlier answers when its readers "
    "change (UC-43 V7.4, UC-10 V7), and the design leaves the copy's rows to the code"
)

_BLANKING: Final = (
    "task S13 under D-1114: a coordinator's act takes the body of a sealed record on every "
    "computer (D-953, D-957, D-987), and the design leaves the rows of the act to the code"
)

_TEXT_AGAIN: Final = (
    "task S-TEXT-AGAIN, the arbiter's ruling of 25 December 2026 under D-1114: a text that an act "
    "took leaves each file that brings the record again, judged by the file's own folder (UC-10 "
    "E17.3)"
)

_ENDED_ACCESS: Final = (
    "task S-ENDED-FOLDERS under D-1114: a deleted or anonymised person leaves every folder, and "
    "the act that ends her access erases the contact that names her account (D-769, D-770)"
)

_KEY_ANSWERS: Final = (
    "task S-STAMP-KEYS under D-1114: the check of the new keys reads its own answers from these "
    "rows until their records arrive (UC-10 E15, UC-44 E2.4)"
)

ADDITIONS: Final[tuple[Addition, ...]] = (
    # The access check erases the row once no access of hers is left, so the table holds an
    # erased contact only as long as a folder may still be open to her.
    Addition(
        "access_to_withdraw",
        _ENDED_ACCESS,
        (
            required("person", "TEXT", "PersonId: whom an act deleted or anonymised"),
            required("account", "TEXT", "StorageAccountId: the contact that the act erased"),
        ),
        key=("person",),
    ),
    Addition(
        "blanked_record",
        _BLANKING,
        (
            required("line", "TEXT", "Fingerprint: the line as its author signed it"),
            required("file", "TEXT", "Fingerprint: the file that holds the record blanked"),
        ),
        key=("line", "file"),
    ),
    Addition(
        "blanking",
        _BLANKING,
        (
            required("act", "TEXT", "RecordId: the act that takes the body"),
            required("target", "TEXT", "RecordId: the record that the act names"),
        ),
        key=("act", "target"),
    ),
    # The first exchange that accepted a file keeps it, so a later copy of the file moves none of
    # its records to another report (D-601).
    Addition(
        "brought_file",
        "the arbiter's ruling of issue 1141 under D-1114: Annotation asks which exchange brought "
        "a record, so that the report of an exchange lists the fields that it changed",
        (
            required("file", "TEXT", "Fingerprint: the accepted file"),
            required("exchange", "TEXT", "the row of exchange_log that brought it"),
        ),
        key=("file",),
    ),
    # The row outlives the receiving turn, so a turn cut short, or a record judged again, still
    # leaves the next turn to take from the store each file whose record does not count (D-694).
    Addition(
        "bundled_file",
        _BUNDLES,
        (
            required("path", "TEXT", "the file's path from «PACHA · name»"),
            required("record", "TEXT", "RecordId: the Bundle record whose bundle delivered it"),
        ),
        key=("path",),
    ),
    # One row per answer copy that arrived, which lets the history hand on the answer at the
    # answer's own place whatever order the copy and the original came in (D-694).
    Addition(
        "carried_answer",
        _ANSWER_COPIES,
        (
            required("copy", "TEXT", "RecordId: the answer copy that carries the answer"),
            required("identifier", "TEXT", "RecordId: the carried answer"),
            required("type", "TEXT", "the carried record's type"),
            required("version", "INTEGER", "int: the carried record's format version"),
            required("author", "TEXT", "PersonId: who answered"),
            required("key", "TEXT", "ComputerKeyId: the key that the answer names"),
            required("time", "TEXT", "DateTime: when the person answered"),
            optional("superseded_record", "TEXT", "RecordId: the version that it replaces"),
            required("body", "TEXT", "the answer's body as the JSON of its line"),
            required("arrived_at", "TEXT", "DateTime (D-371): when the answer itself arrived"),
            optional(
                "counted_from", "TEXT", "DateTime: when a coordinator's decision counted it (CE-7)"
            ),
            required("line", "TEXT", "Fingerprint: the SHA-256 of the answer's line (D-1092)"),
        ),
        key=("copy",),
        indexes=(("identifier",),),
    ),
    # Media's record of a card file notes its card, and the upload reads only the noted
    # cards, so a season whose files are all up costs the exchange no read (D-1056, D-379).
    Addition(
        "changed_card",
        "D-1056: the computer notes each card that a record of one of its files named, "
        "until the upload read the card with that record",
        (
            required("card", "TEXT", "CardId: the card whose media changed"),
            required("record", "TEXT", "RecordId: the latest record that named it"),
        ),
        key=("card",),
    ),
    # The clock keeps one row, the error that its last check measured, so that PACHA
    # writes an estimated time after a restart without a connection (D-371). No record
    # gives the row, so no replay clears it.
    Addition(
        "clock_error",
        "D-371: PACHA saves the last known error of the computer's clock",
        (
            required("id", "INTEGER", "int: always 1, since the file keeps one error"),
            required("error", "INTEGER", "int: microseconds that the computer's clock lags"),
            required("measured_at", "TEXT", "DateTime (D-371): the check's time"),
            optional(
                "off_since",
                "TEXT",
                "Optional[DateTime] (D-602): the first check of the episode in which it is off",
            ),
        ),
    ),
    # Each ConfidentialityCommitment record gives one row, so a waiting row marks the founding
    # checklist's step beside the rows that give the text in their arrival order (D-694,
    # D-813). A refused record keeps its row, marked refused, so that handing it again as
    # waiting gives no mark back (D-370, C52 of D-1079).
    Addition(
        "confidentiality_commitment",
        "the planner's ruling of 3 December 2026 under D-1114: get_sign_up_prefill returns "
        "the text of the latest commitment record in the record series (D-959)",
        (
            required("record", "TEXT", "RecordId: the record that carries the text"),
            required("organisation", "TEXT", "OrganisationId: whose members accept it"),
            required("text", "TEXT", "str: the text as the coordinator wrote it"),
            optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): empty while it waits"),
            flag("refused", "bool: the arrival check refused the record (D-370)"),
        ),
        key=("record",),
    ),
    # The copies that this computer wrote, which its own files bring back only once they are
    # stamped, so an exchange before then writes no second copy (C52 of D-1079). A row names the
    # line, since two records may reuse one identifier and each needs a copy of its own (UC-10 E17).
    Addition(
        "copied_answer",
        _ANSWER_COPIES,
        (
            required("line", "TEXT", "Fingerprint: the answer's line that this computer copied"),
            required("folder", "TEXT", "the folder of the copy"),
            optional(
                "counted_from",
                "TEXT",
                "DateTime: when a decision counts it, as the last copy states",
            ),
        ),
        key=("line", "folder"),
    ),
    Addition(
        "countersignature",
        _KEY_ANSWERS,
        (required("person", "TEXT", "PersonId: whose key the record countersigns"),),
    ),
    # Each Person record that gives a display name keeps one row with its place in the record
    # series, so that of two equal names the one whose record comes first counts on every
    # computer (D-933, D-1091). A refused record keeps its row, marked refused, so that handing
    # it again as waiting gives it no place back (D-370, C52 of D-1079).
    Addition(
        "display_name_record",
        "task Q-S7-NAMES under D-1114: get_display_name_conflict orders two equal display names "
        "by the record series (D-933)",
        (
            required("record", "TEXT", "RecordId: the Person record that gives the name"),
            required("person", "TEXT", "PersonId: the person whom the record names"),
            optional("arrived_at", "TEXT", "Optional[DateTime] (D-371): empty while it waits"),
            flag("refused", "bool: the arrival check refused the record (D-370)"),
        ),
        key=("record",),
    ),
    Addition(
        "exchange_log",
        _EXCHANGE,
        (
            required("computer_key", "TEXT", "ComputerKeyId: this computer's key"),
            required("started_at", "TEXT", "DateTime (D-371): its start"),
            required("finished_at", "TEXT", "DateTime (D-371): its end"),
            required("trigger", "TEXT", "SynchronisationTrigger"),
            required("scope", "TEXT", "SynchronisationScope"),
            required("sent_files", "INTEGER", "int: record files sent"),
            required("sent_records", "INTEGER", "int: records sent"),
            required("received_files", "INTEGER", "int: record files received"),
            required("received_records", "INTEGER", "int: records received"),
            required("outcome", "TEXT", "ExchangeOutcome"),
            optional("reason", "TEXT", "Optional[str]: why the exchange stopped"),
        ),
    ),
    # Only the computer that sends a file sees its check fail, so the count stays here and no
    # replay clears it (UC-10 E29).
    Addition(
        "failed_upload",
        "D-971: a file that failed its check right after an upload three times goes up no "
        "more, and the count outlives a connection lost between two tries",
        (
            required("path", "TEXT", "the path of a medium or of a bundle"),
            required("failures", "INTEGER", "int: its failed checks, three at most"),
        ),
        key=("path",),
    ),
    # The versions of the observation fields as their records state them. Each act that changed a
    # field's readers names the key of the computer that copies the field's answers for it.
    Addition(
        "field_readers",
        _ANSWER_COPIES,
        (
            required("record", "TEXT", "RecordId: the version's ObservationField record"),
            required("field", "TEXT", "ObservationFieldId: the field"),
            optional("readers", "TEXT", "FieldReaders: who may read it; none for a deletion"),
            required("number", "INTEGER", "int: the version's number"),
            required("author", "TEXT", "PersonId: the coordinator who signed the version"),
            required("computer_key", "TEXT", "ComputerKeyId: the key that signed it"),
            optional("arrival_stamp", "TEXT", "DateTime (D-371); none while it waits"),
        ),
        key=("record",),
        indexes=(("field",),),
    ),
    # The fields whose answers the next exchange looks at. No handler may write records, so the
    # handlers note the field and the exchange writes the copies.
    Addition(
        "field_to_move",
        _ANSWER_COPIES,
        (required("field", "TEXT", "ObservationFieldId: a field that may lack answer copies"),),
        key=("field",),
    ),
    # Only an exchange of this computer finds the refusal, so no record gives the row and no
    # replay clears it. An update that rebuilds the file drops the row, and the next exchange
    # that the storage refuses writes it again (S2 of D-1061).
    Addition(
        "folder_refusal",
        "D-769 and D-929: a person whom the storage refuses the shared folder lost her access",
        (
            required("id", "INTEGER", "int: always 1, since a computer has one shared folder"),
            required("refused_at", "TEXT", "DateTime (D-371): the exchange that first met it"),
        ),
    ),
    Addition(
        "founding_record",
        "D-772 and D-1092: the join code carries the fingerprint of the founding record",
        (
            optional(
                "fingerprint",
                "TEXT",
                "Optional[Fingerprint]: the SHA-256 of the record's line",
            ),
        ),
    ),
    Addition(
        "late_count",
        "CE-7, D-370 and D-1114: a refused act that a coordinator counts takes its place in the "
        "history at the arrival of her decision, and takes its refusal back when that decision "
        "stops counting",
        (
            required("id", "TEXT", "RecordId: the late act that counts"),
            required("counted_from", "TEXT", "DateTime (D-371): the later of the two arrivals"),
            required("decision", "TEXT", "RecordId: the first decision that counts it"),
            required("reason", "TEXT", "str: why the arrival check refused the act"),
        ),
    ),
    # Each computer keeps its own last listing of each folder that it reads, so no record gives
    # the rows; a module file rebuilt without them lists each folder whole once (UC-10 main.2).
    Addition(
        "listed_item",
        _LISTING,
        (
            required("folder", "TEXT", "str: the listed folder's path from «PACHA · name»"),
            required("item", "TEXT", "StoreItemId: the storage's identifier of the file or folder"),
            required("parent", "TEXT", "StoreItemId: the identifier of the folder that holds it"),
            required("name", "TEXT", "str: its name inside that folder"),
            flag("is_folder", "bool: the item is a folder"),
            required("size", "INTEGER", "int: its size in bytes"),
            required("modified", "TEXT", "str: the storage's time of its last change"),
            flag("changed", "bool: its content changed since the repair last looked"),
        ),
        key=("folder", "item"),
    ),
    Addition(
        "listing_mark",
        _LISTING,
        (
            required("folder", "TEXT", "str: the listed folder's path from «PACHA · name»"),
            optional(
                "root", "TEXT", "Optional[StoreItemId]: the folder's identifier; none if missing"
            ),
            optional("mark", "TEXT", "Optional[ListingMark]: none on a network drive"),
        ),
        key=("folder",),
    ),
    # The flags of a model's weights follow its records, so a replay rebuilds them.
    Addition(
        "model_weights",
        _WEIGHTS,
        (
            required("model", "TEXT", "ModelId"),
            flag("registered", "bool: a Model record of it counts"),
            flag("retired", "bool: a deletion of its weights counts (D-853)"),
            flag("removed", "bool: a removal of the model counts (D-228)"),
            flag("gone", "bool: a record says its file left the cloud store (D-895)"),
        ),
        key=("model",),
    ),
    # Each computer reaches the organisation's folders by paths of its own, and no record says
    # which storage holds them, so no record gives the row and no replay clears it. The row keeps
    # the path of the whole folder or one path for each lone folder, as FolderPaths tells them
    # apart (folder_paths.py; UC-46 main.1).
    Addition(
        "organisation_folder",
        "the planner's ruling of 20 November 2026 under D-1114: the module's file keeps "
        "the place of the organisation's folder, which the storage adapter reads at every "
        "start (D-361, D-1057); D-954: a computer that joins checks the founding file with the "
        "founder's first key, before the founding record arrives; the arbiter's decision of 15 "
        "December 2026 under D-1114: get_storage_client gives the storage beside the client",
        (
            required("id", "INTEGER", "int: always 1, since a computer has one folder"),
            optional("root", "TEXT", "Optional[str]: the path of «PACHA · name» in the store"),
            optional("shared", "TEXT", "Optional[str]: the path of a lone shared folder"),
            optional(
                "coordinators", "TEXT", "Optional[str]: the path of a lone coordinators' folder"
            ),
            optional("third", "TEXT", "Optional[str]: the path of a lone third folder"),
            required("storage", "TEXT", "StorageKind: the storage that holds the folder"),
            optional(
                "founder_key", "TEXT", "Optional[str]: the founder's public key, if she joined"
            ),
        ),
    ),
    # The version stands in her row beside what the file gave, so whatever empties or deletes the
    # row also makes the next exchange read the file again. An anonymisation or a deletion that the
    # arrival check refuses thus takes no name for good (D-370, D-770).
    Addition(
        "person",
        "the arbiter's ruling of 28 December 2026 under D-1114: each exchange reads a person file "
        "only when the store's listing shows a version that this computer has not read",
        (
            optional(
                "names_version",
                "TEXT",
                "Optional[str]: the version read of her file in the shared folder",
            ),
            optional(
                "contact_version",
                "TEXT",
                "Optional[str]: the version read of her file in the coordinators' folder",
            ),
        ),
    ),
    Addition(
        "received_file",
        _EXCHANGE,
        (
            required("path", "TEXT", "the file's path from «PACHA · name»"),
            optional("file_key", "TEXT", "ComputerKeyId: the key its first line names"),
            optional("folder", "TEXT", "SharedFolder: the folder its first line names"),
            optional("number", "INTEGER", "int: its place in its key's series"),
            optional("fingerprint", "TEXT", "Fingerprint: its own, once it passed"),
            required("state", "TEXT", "FileState: accepted, rejected, waiting or left unread"),
            optional(
                "reason", "TEXT", "Optional[str]: why it was rejected, waits or is left unread"
            ),
            optional("arrived_at", "TEXT", "DateTime (D-371): the later stamp"),
            required("seen_at", "TEXT", "DateTime (D-371): when this computer saw it"),
            optional("content", "TEXT", "Optional[str]: its lines while it waits"),
            optional("unread_format", "INTEGER", "Optional[int]: its format while left unread"),
        ),
        key=("path",),
    ),
    # A backup finds each file by the hash of its bytes, and a file that waits keeps its bytes in
    # its row. The hash also shows when the disk changed them (UC-15 main.2, main.4). A file that
    # waits may hold the text of an erased message, which no later backup may hold, so its row then
    # keeps a second version for the backups (D-957).
    Addition(
        "received_file",
        "task S16-LAND under D-1114: a backup copies every record file as it is, one that still "
        "waits included (D-972), and the design leaves the columns of the exchange to the code",
        (
            optional("blanked_content", "TEXT", "Optional[str]: its lines without taken texts"),
            optional("content_sha256", "TEXT", "Optional[str]: the hash of what a backup copies"),
        ),
    ),
    # Annotation's consensus rule reads when a grant's removal arrived, through the
    # people view, so it finds the records that supersede a grant (D-947, D-1091). The same
    # reading looks up the few records that name or delete a person by their type, since each
    # judged answer asks it among every record of the organisation (QA-8, UC-36).
    Addition(
        "record",
        _EXCHANGE,
        (
            required("arrived_at", "TEXT", "DateTime (D-371): its file's later stamp"),
            required("file", "TEXT", "Fingerprint: the file that carried it"),
            required("line", "TEXT", "Fingerprint (D-1092): the SHA-256 of its line"),
        ),
        indexes=(("superseded_record",), ("type", "arrived_at")),
    ),
    # The shell tells the coordinators of the acts that they may count, and the list of refused
    # acts leaves these acts out (CE-7, UC-10 E9, E18, E23).
    Addition(
        "refused_act",
        "D-1114, the arbiter's ruling of 17 December 2026 on the notices of UC-10: the act check "
        "keeps whether a coordinator may count the act",
        (
            flag(
                "coordinator_may_count",
                "bool: it only arrived after its author's access or role ended (CE-7)",
            ),
        ),
    ),
    Addition(
        "registration_rejection",
        _KEY_ANSWERS,
        (required("person", "TEXT", "PersonId: whom the refused registration names"),),
    ),
    # A record's row names one file. Each other accepted file that holds the record with a text has
    # a row here, so an act on the record finds every file without reading one.
    Addition(
        "resent_record",
        _TEXT_AGAIN,
        (
            required("line", "TEXT", "Fingerprint: the line as its author signed it"),
            required("file", "TEXT", "Fingerprint: the file that holds the record again"),
            required("identifier", "TEXT", "RecordId"),
            required("type", "TEXT", "str"),
            optional("superseded_record", "TEXT", "Optional[RecordId]"),
            optional("field", "TEXT", "str: the field that an answer names, whatever it reads"),
        ),
        key=("line", "file"),
    ),
    # Of two records with one identifier and different content, the copy with the
    # earliest stamp counts; each other copy stays here, out of the record table that the
    # other modules read, and only the shell hears of it (UC-10 E17, D-583).
    Addition(
        "reused_record",
        "the planner's ruling of 2 December 2026 under D-1114: a copy that reuses another "
        "record's identifier stays in the history, marked as a reused identifier, with "
        "no row in refused_act (UC-10 E17, D-583)",
        (
            required("line", "TEXT", "Fingerprint (D-1092): the SHA-256 of its line"),
            required("identifier", "TEXT", "RecordId: the identifier it reuses"),
            required("type", "TEXT", "str"),
            required("version", "INTEGER", "int"),
            required("author", "TEXT", "PersonId"),
            required("key", "TEXT", "ComputerKeyId"),
            required("time", "TEXT", "DateTime"),
            optional("superseded_record", "TEXT", "Optional[RecordId]"),
            required("body", "TEXT", "dict[str, object]"),
            required("arrived_at", "TEXT", "DateTime (D-371): its file's later stamp"),
            required("file", "TEXT", "Fingerprint: the file that carried it"),
        ),
        key=("line",),
        indexes=(("identifier",),),
    ),
    # The founding record and each client record carry the two facts, and the class of the
    # diagram keeps the client's identifier alone.
    Addition(
        "storage_client",
        "the arbiter's decision of 15 December 2026 under D-1114: get_storage_client gives a "
        "coordinator the audience and the secret's expiry of the client in force (UC-46 V3.1)",
        (
            optional("secret_expiry", "TEXT", "Optional[Date]: the day the secret expires"),
            optional("audience", "TEXT", "Optional[ClientAudience]: whom the client admits"),
        ),
    ),
    # Each computer finds the store's state at its own exchanges, so no record gives the
    # row, and no replay clears it.
    Addition(
        "store_room",
        "D-891: the enforcement point reads whether the store takes this computer's writes",
        (
            required("id", "INTEGER", "int: always 1, since a computer has one store"),
            required("writes", "TEXT", "StoreWrites"),
            required("writes_since", "TEXT", "DateTime (D-371): when that state began"),
            optional("items", "INTEGER", "Optional[int]: the last count of items"),
            optional("counted_at", "TEXT", "Optional[DateTime] (D-371): its time"),
            optional("room_low_since", "TEXT", "Optional[DateTime] (D-371): warned"),
            optional("items_high_since", "TEXT", "Optional[DateTime] (D-890): told"),
        ),
    ),
    # Each computer finds a silent store at its own exchanges, so no record gives the row, and no
    # replay clears it.
    Addition(
        "store_silence",
        "CE-4 and D-370: the enforcement point reads whether the cloud store answered",
        (
            required("id", "INTEGER", "int: always 1, since a computer has one store"),
            # Only an exchange of the same key ends the silence, so the row counts for no other
            # key (UC-10 E12).
            required("computer_key", "TEXT", "ComputerKeyId: the key whose exchange met it"),
        ),
    ),
    # The first act in arrival order that admits experts and specialists to a field and that
    # Annotation counts names the computer that makes the third folder. The rows stay through a
    # replay, so that computer makes the folder once (C52 of D-1079).
    Addition(
        "third_folder_act",
        "the planner's ruling of 17 December 2026 under D-1114: the computer whose key "
        "signed the first act that admits experts and specialists makes the third folder "
        "(D-955)",
        (
            required("record", "TEXT", "RecordId: an act that admits experts and specialists"),
            required("computer_key", "TEXT", "ComputerKeyId: the key that signed it"),
            # The act's arrival stamp, which with its record orders it beside an act that
            # lands late (D-1091). An act that waits on the computer that signed it has none.
            optional("arrival_stamp", "TEXT", "DateTime (D-371): the later stamp of its file"),
            flag("made", "bool: this computer made the folder while this act named its maker"),
        ),
        key=("record",),
    ),
    # A copy whose blanking no act names yet waits a day before it counts as an edited one.
    Addition(
        "unvouched_copy",
        _BLANKING,
        (
            required("path", "TEXT", "the copy's path from «PACHA · name»"),
            required("seen_at", "TEXT", "DateTime (D-371): when this computer first saw it so"),
        ),
        key=("path",),
    ),
    # The list of background work keeps each task; this row ties a card to its task, so
    # the next run goes on with the same task and a cancelled card waits for its restart
    # (UC-50 V1.2, V5; D-575, D-936).
    Addition(
        "upload_task",
        "D-936: the computer keeps the task of each card whose upload did not finish, so "
        "the card keeps one task and a cancelled card waits for its restart",
        (
            required("card", "TEXT", "CardId: the card whose files the task uploads"),
            required("task", "TEXT", "TaskId: the card's task in the list (D-1059)"),
            required("state", "TEXT", "UploadTaskState: why the upload did not finish"),
            # The arrival key of the last restart that the card took, so a replay of
            # that record or of an earlier one restarts nothing (C52 of D-1079, D-1091).
            optional(
                "restart_stamp",
                "TEXT",
                "Optional[DateTime] (D-371): the later stamp of its last restart",
            ),
            optional(
                "restart_record",
                "TEXT",
                "Optional[RecordId]: the record of its last restart",
            ),
        ),
        key=("card",),
    ),
    # Only the computer that holds a card's files uploads them, so no record carries the
    # upload and no replay clears the row (D-574, D-584).
    Addition(
        "uploaded_medium",
        "D-584: the computer notes each medium whose every copy matched the storage's "
        "hash, so an upload that stopped resumes at the first file not noted",
        (
            required("medium", "TEXT", "MediaId: the medium"),
            required("checked_at", "TEXT", "DateTime (D-371): the check that matched"),
        ),
        key=("medium",),
    ),
    # A copy that loses the count, or moves to an earlier stamp, leaves a row at its
    # former place. The count of arrivals up to any later checkpoint then grows, so every
    # subscriber past that place replays, as it does for a late record (C52 of D-1079).
    Addition(
        "vacated_place",
        "C52 of D-1079 and D-601: an earlier copy that takes the count, or a copy that "
        "moves to an earlier stamp, makes every subscriber past its former place replay",
        (
            required("number", "INTEGER", "int: tells apart two rows of one place"),
            required("arrived_at", "TEXT", "DateTime (D-371): the stamp it left"),
            required("identifier", "TEXT", "RecordId: the record whose copy left"),
        ),
        key=("number",),
    ),
    # The listing of the cloud store's weights files comes from no record, so no replay
    # clears it; each move of the weights lists the files again.
    Addition(
        "weights_file",
        _WEIGHTS,
        (
            required("path", "TEXT", "str: the file's path from «PACHA · name»"),
            required("model", "TEXT", "ModelId"),
            required("size", "INTEGER", "int: the file's size in bytes"),
        ),
        key=("path",),
        indexes=(("model",),),
    ),
)
