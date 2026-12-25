"""The root of a storage, from which rclone serves the store's paths under it.

PACHA names everything in the store by one path, whichever storage holds it, while rclone reads a
path only from the root of one remote. ``StoreRoot`` turns one form into the other, for a network
drive (``network_drives``) and for a web storage (``web_roots``).
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StoreRoot:
    r"""A root that rclone serves, with the start of every store path under it.

    Attributes:
        remote: rclone's name of the root, such as «/», «Z:/» or
            «pacha-drive-0123456789abcdef,root_folder_id=1AbC:».
        prefix: The root's path in the store, which starts every path under the root: empty for
            «/», «Z:» for «Z:\», and «pacha-drive-0123456789abcdef/1AbC» for a web folder.
    """

    remote: str
    prefix: str

    def inside(self, path: str) -> str:
        """Cut this root from a store path, which rclone then reads at the root.

        Args:
            path: The path in the store, which lies under this root, such as «Z:/Proyectos».

        Returns:
            The path from the root, such as «Proyectos» under «Z:/», the whole path under «/»,
            and an empty path for the root itself.
        """
        return path.removeprefix(self.prefix).removeprefix("/")

    def outside(self, path: str) -> str:
        """Put this root back in front of a path that rclone gives from the root.

        Args:
            path: The path from the root, such as «Proyectos/PACHA · Bosque».

        Returns:
            The path in the store, such as «Z:/Proyectos/PACHA · Bosque».
        """
        return "/".join(part for part in (self.prefix, path) if part)
