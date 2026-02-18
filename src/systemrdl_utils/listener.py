"""Tree builder using systemrdl-compiler's walker/listener pattern."""

from __future__ import annotations

from systemrdl import RDLListener, RDLWalker
from systemrdl.node import AddrmapNode, FieldNode, RegfileNode, RegNode, RootNode

from .nodes import AddressMap, Field, Node, Register, RegisterFile


class Listener(RDLListener):
    """Walks a systemrdl-compiler node tree and builds an in-memory tree of
    wrapper nodes.

    The node_classes parameter allows downstream packages to substitute their
    own subclasses for any node type.
    """

    def __init__(self, node_classes: dict[str, type] | None = None) -> None:
        self._classes: dict[str, type] = {
            "addrmap": AddressMap,
            "regfile": RegisterFile,
            "register": Register,
            "field": Field,
        }
        if node_classes:
            self._classes.update(node_classes)

        self._stack: list[Node] = []
        self.top_node: AddressMap | None = None

    @property
    def _current(self) -> Node:
        return self._stack[-1]

    def _push(self, node: Node) -> None:
        if self._stack:
            self._current.append(node)
        self._stack.append(node)

    def _pop(self) -> None:
        self.top_node = self._stack.pop()

    def enter_Addrmap(self, node: AddrmapNode) -> None:
        parent = self._current if self._stack else None
        self._push(self._classes["addrmap"](node, parent))

    def exit_Addrmap(self, node: AddrmapNode) -> None:
        self._pop()

    def enter_Regfile(self, node: RegfileNode) -> None:
        self._push(self._classes["regfile"](node, self._current))

    def exit_Regfile(self, node: RegfileNode) -> None:
        self._pop()

    def enter_Reg(self, node: RegNode) -> None:
        self._push(self._classes["register"](node, self._current))

    def exit_Reg(self, node: RegNode) -> None:
        self._pop()

    def enter_Field(self, node: FieldNode) -> None:
        self._push(self._classes["field"](node, self._current))

    def exit_Field(self, node: FieldNode) -> None:
        self._pop()

    def walk(self, node: RootNode | AddrmapNode, unroll: bool = True) -> None:
        if isinstance(node, RootNode):
            node = node.top
        RDLWalker(unroll=unroll).walk(node, self)
