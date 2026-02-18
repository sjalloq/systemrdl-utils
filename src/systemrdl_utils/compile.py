"""Convenience functions for compiling RDL and building node trees."""

from __future__ import annotations

from pathlib import Path

from systemrdl import RDLCompiler
from systemrdl.node import AddrmapNode, RootNode

from .listener import Listener
from .nodes import AddressMap


def build_tree(
    node: RootNode | AddrmapNode,
    *,
    node_classes: dict[str, type] | None = None,
) -> AddressMap:
    """Build a wrapper node tree from an already-elaborated systemrdl node.

    Args:
        node: An elaborated RootNode or AddrmapNode from systemrdl-compiler.
        node_classes: Optional dict mapping node type keys ("addrmap",
            "regfile", "register", "field") to custom Node subclasses.

    Returns:
        The root AddressMap (or subclass) of the built tree.
    """
    listener = Listener(node_classes=node_classes)
    listener.walk(node)
    return listener.top_node


def compile_rdl(
    *rdl_files: str | Path,
    incl_search_paths: list[str | Path] | None = None,
    udps: list[type] | None = None,
    node_classes: dict[str, type] | None = None,
) -> AddressMap:
    """Compile RDL files and return a wrapper node tree.

    Args:
        *rdl_files: One or more paths to .rdl files to compile.
        incl_search_paths: Optional list of directories to search for
            `include directives.
        udps: Optional list of UDP definition classes to register.
        node_classes: Optional dict mapping node type keys to custom
            Node subclasses (passed through to build_tree).

    Returns:
        The root AddressMap of the compiled and built tree.

    Raises:
        systemrdl.RDLCompileError: If compilation fails.
    """
    rdlc = RDLCompiler()

    if udps:
        for udp in udps:
            rdlc.register_udp(udp, soft=False)

    search_paths = [str(p) for p in incl_search_paths] if incl_search_paths else None

    for f in rdl_files:
        rdlc.compile_file(str(f), incl_search_paths=search_paths)

    root = rdlc.elaborate()
    return build_tree(root, node_classes=node_classes)
