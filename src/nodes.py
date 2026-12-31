# *-* encoding: utf-8 *-*
"""
Copyright (c) Copyright 2024 Scratch-Language Developers
https://github.com/IsBenben/Scratch-Language
License under the Apache License, version 2.0
"""

from __future__ import annotations
from utils import generate_id
import copy
from typing import TypeVar

INDENT = '  '

class Node:
    def node_type_name(self) -> str:
        return type(self).__name__
    
    def dump(self, indent=''):
        return ''

    @staticmethod
    def dump_list(list, indent='') -> str:
        if not list:
            return indent + '[*No elements*]\n'
        result = indent + '[\n'
        for item in list:
            if isinstance(item, Node):
                result += item.dump(indent + INDENT)
            else:
                result += indent + INDENT + item + '\n'
        result += indent + ']\n'
        return result
    
    # Support for "copy" module
    @property
    def _copy_keys(self):
        return {k: v for k, v in self.__dict__.items() if not k.startswith('_')}

    def __copy__(self):
        return type(self)(**self._copy_keys)

    def __deepcopy__(self, memo):
        return type(self)(**copy.deepcopy(self._copy_keys, memo))

class Statement(Node):
    def dump(self, indent=''):
        return indent + 'Statement {N/A}\n'

STATEMENT_TYPE = None | list[Statement] | Statement

class Block(Statement):
    def __init__(self, body: STATEMENT_TYPE = None):
        if isinstance(body, Block):
            body = body.body
        if body is None:
            body = []
        if isinstance(body, Statement):
            body = [body]
        self.body: list[Statement] = body
    
    def dump(self, indent=''):
        result = indent + 'Block {\n'
        result += Node.dump_list(self.body, indent + INDENT)
        result += indent + '}\n'
        return result

class Program(Block):
    def dump(self, indent=''):
        result = indent + 'Program {\n'
        result += Node.dump_list(self.body, indent + INDENT)
        result += indent + '}\n'
        return result

class Expression(Statement):
    def dump(self, indent=''):
        return indent + 'Expression {N/A}\n'

class Factor(Expression):
    def dump(self, indent=''):
        return indent + 'Factor {N/A}\n'

class Number(Factor):
    def __init__(self, value: float):
        self.value: float = value
    
    def dump(self, indent=''): 
        return indent + 'Number ' + str(self.value) + '\n'

class String(Factor):
    def __init__(self, value: str):
        self.value: str = value
    
    def dump(self, indent=''): 
        return indent + 'String ' + str(self.value) + '\n'

# Boolean implement with FunctionCall

def create_boolean(boolean: bool | Node) -> FunctionCall:
    if boolean is True:
        return FunctionCall('operator_not', [])  # not() -> true
    if boolean is False:
        return FunctionCall('operator_not', [FunctionCall('operator_not', [])])  # not(true) -> false
    assert isinstance(boolean, Node)
    if not is_boolean(boolean):
        raise ValueError('Node is not a boolean')
    return create_boolean(value_of_boolean(boolean))

def is_boolean(node: Node) -> bool:
    if not isinstance(node, FunctionCall) or not node.always_builtin:
        return False
    is_boolean_arg = len(node.args) == 0 \
                         or len(node.args) == 1 \
                         and is_boolean(node.args[0])
    return node.name == 'operator_not' \
               and is_boolean_arg

def value_of_boolean(node: Node) -> bool:
    if not is_boolean(node):
        raise ValueError('Node is not a boolean')
    assert isinstance(node, FunctionCall)
    if len(node.args) == 0:  # not() -> true
        return True
    return not value_of_boolean(node.args[0])

class Identifier(Factor):
    def __init__(self, name: str):
        self.name: str = name
    
    def dump(self, indent=''):
        return indent + 'Identifier ' + self.name + '\n'

class FunctionCall(Factor):
    def __init__(self, name: str, args: list[Statement], always_builtin: bool = True):
        self.name: str = name
        self.args: list[Statement] = args
        self.always_builtin: bool = always_builtin
    
    def dump(self, indent=''):
        result = indent + 'FunctionCall {\n'
        result += indent + INDENT + '[str] ' + self.name + '\n'
        result += Node.dump_list(self.args, indent + INDENT)
        result += indent + INDENT + '[bool] ' + str(self.always_builtin) + '\n'
        result += indent + '}\n'
        return result

class VariableDeclaration(Statement):
    def __init__(self, name: str, is_const: bool, is_array: bool):
        self.name: str = name
        if is_const and is_array:
            raise ValueError('Variable cannot be both constant and an array')
        self.is_const: bool = is_const
        self.is_array: bool = is_array
    
    def dump(self, indent=''):
        result = indent + 'VariableDeclaration {\n'
        result += indent + INDENT + '[str] ' + self.name + '\n'
        result += indent + INDENT + '[bool] ' + str(self.is_const) + '\n'
        result += indent + INDENT + '[bool] ' + str(self.is_array) + '\n'
        result += indent + '}\n'
        return result

class FunctionDeclaration(Statement):
    def __init__(self, name: str, args: list[str], body: Block, attributes: list[str], param_types: dict[str, str] | None = None, return_type: str | None = None):
        self.name: str = name
        self.args: list[str] = args
        self.body: Block = body
        self.attributes: list[str] = attributes
        self.param_types: dict[str, str] = param_types or {}
        self.return_type: str | None = return_type  # None=const(no return), 'var', or struct name
    
    def dump(self, indent=''):
        result = indent + 'FunctionDeclaration {\n'
        result += indent + INDENT + '[str] ' + self.name + '\n'
        result += self.dump_list(self.args, indent + INDENT)
        if self.param_types:
            result += indent + INDENT + '[param_types] ' + str(self.param_types) + '\n'
        if self.return_type is not None:
            result += indent + INDENT + '[return_type] ' + self.return_type + '\n'
        result += self.body.dump(indent + INDENT)
        result += self.dump_list(self.attributes, indent + INDENT)
        result += indent + '}\n'
        return result

class Custom(Block):
    def __init__(self, name: str):
        self.name: str = name
    
    def dump(self, indent=''):
        return indent + 'Custom ' + self.name + '\n'

class Clone(Statement):
    def __init__(self, clone: Block):
        self.clone = clone
        self._clone_comparison = FunctionCall('control_if', [
            FunctionCall('operator_equals', [
                Identifier(generate_id(('variable', 'clone', None))),
                String(generate_id(('clone', self))),
            ]),
            clone,
        ])
        self._parent = Block([
            FunctionCall('data_setvariableto', [
                Identifier(generate_id(('variable', 'clone', None))),
                String(generate_id(('clone', self)))
            ]),
            FunctionCall('control_create_clone_of', [
                FunctionCall('control_create_clone_of_menu', [Custom('_myself_')])
            ],
        )])
    
    def dump(self, indent=''):
        result = indent + 'Clone {\n'
        result += self.clone.dump(indent + INDENT)
        result += indent + '}\n'
        return result

class ListIdentifier(Identifier):
    def __init__(self, name: str | Identifier):
        self.name: str = name if isinstance(name, str) else name.name
    
    def dump(self, indent=''):
        return indent + 'ListIdentifier ' + self.name + '\n'

class StructField:
    def __init__(self, name: str, is_const: bool = False, default_value: Expression | None = None):
        self.name: str = name
        self.is_const: bool = is_const
        self.default_value: Expression | None = default_value
    
    def dump(self, indent=''):
        result = indent + 'StructField {\n'
        result += indent + INDENT + '[str] ' + self.name + '\n'
        result += indent + INDENT + '[bool] ' + str(self.is_const) + '\n'
        if self.default_value is not None:
            result += indent + INDENT + '[default] ' + self.default_value.dump(indent + INDENT) + '\n'
        result += indent + '}\n'
        return result

class StructDefinition(Statement):
    def __init__(self, name: str, fields: list[StructField]):
        self.name: str = name
        self.fields: list[StructField] = fields
        # Separate static fields (const) from instance fields (var)
        self.static_fields: list[StructField] = [f for f in fields if f.is_const]
        self.instance_fields: list[StructField] = [f for f in fields if not f.is_const]
    
    def dump(self, indent=''):
        result = indent + 'StructDefinition {\n'
        result += indent + INDENT + '[str] ' + self.name + '\n'
        result += indent + INDENT + '[fields]\n'
        for field in self.fields:
            result += field.dump(indent + INDENT + INDENT)
        result += indent + '}\n'
        return result

class StructLiteral(Expression):
    def __init__(self, struct_name: str, args: list[Expression]):
        self.struct_name: str = struct_name
        self.args: list[Expression] = args
    
    def dump(self, indent=''):
        result = indent + 'StructLiteral {\n'
        result += indent + INDENT + '[str] ' + self.struct_name + '\n'
        result += indent + INDENT + '[args]\n'
        for arg in self.args:
            if isinstance(arg, Node):
                result += arg.dump(indent + INDENT + INDENT)
            else:
                result += indent + INDENT + INDENT + str(arg) + '\n'
        result += indent + '}\n'
        return result

class MemberAccess(Expression):
    def __init__(self, object_name: str, member_name: str):
        self.object_name: str = object_name
        self.member_name: str = member_name
    
    def dump(self, indent=''):
        result = indent + 'MemberAccess {\n'
        result += indent + INDENT + '[str] ' + self.object_name + '.' + self.member_name + '\n'
        result += indent + '}\n'
        return result

class MemberAssignment(Statement):
    def __init__(self, object_name: str, member_name: str, value: Expression):
        self.object_name: str = object_name
        self.member_name: str = member_name
        self.value: Expression = value
    
    def dump(self, indent=''):
        result = indent + 'MemberAssignment {\n'
        result += indent + INDENT + '[str] ' + self.object_name + '.' + self.member_name + '\n'
        result += indent + INDENT + '[value]\n'
        if isinstance(self.value, Node):
            result += self.value.dump(indent + INDENT + INDENT)
        else:
            result += indent + INDENT + INDENT + str(self.value) + '\n'
        result += indent + '}\n'
        return result

class Macro(Statement):
    def __init__(self, name: str, args: list[str], body: STATEMENT_TYPE):
        self.name: str = name
        self.args: list[str] = args
        self.body: None | list[Statement] | Statement = body

class Return(Statement):
    def __init__(self, value: Expression | None = None):
        self.value: Expression | None = value
    
    def dump(self, indent=''):
        result = indent + 'Return {\n'
        if self.value is not None:
            result += indent + INDENT + '[value]\n'
            if isinstance(self.value, Node):
                result += self.value.dump(indent + INDENT + INDENT)
            else:
                result += indent + INDENT + INDENT + str(self.value) + '\n'
        result += indent + '}\n'
        return result

class NodeVisitor:
    def visit(self, node: Node):
        return getattr(self, 'visit_' + type(node).__name__, self.visit_error)(node)
    
    def visit_Statement(self, node: Statement):
        pass

    def visit_Block(self, node: Block):
        for statement in node.body:
            self.visit(statement)

    def visit_Program(self, node: Program):
        for statement in node.body:
            self.visit(statement)

    def visit_Expression(self, node: Expression):
        pass
    
    def visit_Factor(self, node: Factor):
        pass

    def visit_Number(self, node: Number):
        pass
    
    def visit_String(self, node: String):
        pass

    def visit_Identifier(self, node: Identifier):
        pass
    
    def visit_FunctionCall(self, node: FunctionCall):
        for arg in node.args:
            self.visit(arg)

    def visit_VariableDeclaration(self, node: VariableDeclaration):
        pass

    def visit_FunctionDeclaration(self, node: FunctionDeclaration):
        self.visit(node.body)

    def visit_Custom(self, node: Custom):
        pass

    def visit_Clone(self, node: Clone):
        pass

    def visit_ListIdentifier(self, node: ListIdentifier):
        pass

    def visit_StructDefinition(self, node: StructDefinition):
        pass

    def visit_StructLiteral(self, node: StructLiteral):
        for arg in node.args:
            if isinstance(arg, Node):
                self.visit(arg)

    def visit_MemberAccess(self, node: MemberAccess):
        pass

    def visit_MemberAssignment(self, node: MemberAssignment):
        if isinstance(node.value, Node):
            self.visit(node.value)

    def visit_Return(self, node: Return):
        if isinstance(node.value, Node):
            self.visit(node.value)

    def visit_error(self, node: Node):
        raise TypeError(f'Method visit_{type(node).__name__} is not defined')

class NodeTransformer(NodeVisitor):
    # visit_xxx method usage:
    # return Node: replace with
    # return None: keep old

    def visit_Block(self, node: Block):
        for i, statement in enumerate(node.body):
            result = self.visit(statement)
            if result is not None:
                node.body[i] = result
        return node

    def visit_Program(self, node: Program):
        for i, statement in enumerate(node.body):
            result = self.visit(statement)
            if result is not None:
                node.body[i] = result
        return node
    
    def visit_FunctionCall(self, node: FunctionCall):
        for i, arg in enumerate(node.args):
            result = self.visit(arg)
            if result is not None:
                node.args[i] = result
        return node

    def visit_FunctionDeclaration(self, node: FunctionDeclaration):
        result = self.visit(node.body)
        if result is not None:
            node.body = result
        return node
    
    def visit_Clone(self, node: Clone):
        result = self.visit(node.clone)
        if result is not None:
            node.clone = result
        return node

    def visit_error(self, node: Node):
        raise TypeError(f'Method visit_{type(node).__name__} is not defined')
