"""Type-only declaration of the native ctypes structure field ABI."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from _ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]  # Exact ctypes field type has no public stub equivalent.
    from collections.abc import Sequence

    StructureFields = Sequence[
        tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]
    ]
