from __future__ import annotations
from dataclasses import dataclass
from error import raise_error, Error
from nodes import FunctionDeclaration
# *-* encoding: utf-8 *-*
"""
Copyright (c) Copyright 2024 Scratch-Language Developers
https://github.com/IsBenben/Scratch-Language
License under the Apache License, version 2.0
"""

from typing import Optional, Literal, TYPE_CHECKING

if TYPE_CHECKING:
    from nodes import StructDefinition

# Record of Interpreter

VariableType = Literal['variable', 'argument']

@dataclass
class Variable:
    type: VariableType
    name: str
    # type of "more":
    #   bool if type == 'variable'
    #   str if type == 'argument'
    more: bool | str
    # change_counts:
    #   the variable change counts
    #   argument cannot change, so it's always 0
    change_counts: int

@dataclass
class StructInfo:
    """Information about a struct type"""
    name: str
    fields: dict[str, 'StructFieldInfo']  # field_name -> field_info
    static_fields: dict[str, 'StructFieldInfo']  # static_field_name -> field_info

@dataclass
class StructFieldInfo:
    """Information about a struct field"""
    name: str
    is_const: bool
    default_value: str | None  # string representation of default value, None if no default

@dataclass
class StructInstanceInfo:
    """Information about a struct instance variable"""
    struct_name: str  # name of the struct type
    field_names: dict[str, str]  # field_name -> variable_name (the generated variable name)

class Record:
    def __init__(self, parent: Optional[Record] = None):
        self.parent = parent
        self.variables: dict[str, Variable] = {}
        self.functions: dict[str, FunctionDeclaration] = {}  # the function names is its hash
        self.structs: dict[str, StructInfo] = {}  # struct definitions
        self.struct_instances: dict[str, StructInstanceInfo] = {}  # struct instance variables
    
    def declare_variable(self, type: VariableType, name: str, more: bool | str) -> None:
        # Overrides function arguments, but not variables
        # Overrides variables declaration is forbidden
        if name in self.variables and self.variables[name].type == 'variable':
            raise_error(Error('Record', f'Variable "{name}" already declared'))
        if name in self.functions:
            raise_error(Error('Record', f'Variable "{name}" conflicts with function'))
        # The information of variable node less than Variable data class
        self.variables[name] = (Variable(type, name, more, 0))
    
    def declare_function(self, node: FunctionDeclaration) -> None:
        name = node.name
        if name in self.functions:
            raise_error(Error('Record', f'Function "{name}" already declared'))
        if name in self.variables:
            raise_error(Error('Record', f'Function "{name}" conflicts with variable'))
        # Known the node, then known the information of the function
        self.functions[name] = node

    def declare_struct(self, struct_info: StructInfo) -> None:
        """Declare a struct type"""
        name = struct_info.name
        if name in self.structs:
            raise_error(Error('Record', f'Struct "{name}" already declared'))
        if name in self.variables:
            raise_error(Error('Record', f'Struct "{name}" conflicts with variable'))
        if name in self.functions:
            raise_error(Error('Record', f'Struct "{name}" conflicts with function'))
        self.structs[name] = struct_info

    def declare_struct_instance(self, name: str, instance_info: StructInstanceInfo) -> None:
        """Declare a struct instance variable"""
        if name in self.variables:
            raise_error(Error('Record', f'Variable "{name}" already declared'))
        if name in self.functions:
            raise_error(Error('Record', f'Variable "{name}" conflicts with function'))
        self.struct_instances[name] = instance_info

    def resolve_variable(self, name: str) -> Record:
        # The resolve functions return the record where the variable is declared
        if name in self.variables:
            return self
        if name in self.struct_instances:
            return self
        if self.parent is not None:
            return self.parent.resolve_variable(name)
        raise_error(Error('Record', f'Variable "{name}" not declared'))
    
    def resolve_function(self, name: str) -> Record:
        if name in self.functions:
            return self
        if self.parent is not None:
            return self.parent.resolve_function(name)
        raise_error(Error('Record', f'Function "{name}" not declared'))
    
    def resolve_struct(self, name: str) -> Record:
        """Resolve a struct type definition"""
        if name in self.structs:
            return self
        if self.parent is not None:
            return self.parent.resolve_struct(name)
        raise_error(Error('Record', f'Struct "{name}" not declared'))

    def has_variable(self, name: str) -> bool:
        # Try find the variable, if found, return True, else return False
        if name in self.variables:
            return True
        if name in self.struct_instances:
            return True
        if self.parent is not None:
            return self.parent.has_variable(name)
        return False

    def has_function(self, name: str) -> bool:
        # See method "has_variable"
        if name in self.functions:
            return True
        if self.parent is not None:
            return self.parent.has_function(name)
        return False

    def has_struct(self, name: str) -> bool:
        """Check if a struct type is declared"""
        if name in self.structs:
            return True
        if self.parent is not None:
            return self.parent.has_struct(name)
        return False

    def get_struct_instance(self, name: str) -> StructInstanceInfo:
        """Get struct instance info for a variable"""
        if name in self.struct_instances:
            return self.struct_instances[name]
        if self.parent is not None:
            return self.parent.get_struct_instance(name)
        raise_error(Error('Record', f'Variable "{name}" is not a struct instance'))

    def get_struct_definition(self, name: str) -> StructInfo:
        """Get struct definition info"""
        if name in self.structs:
            return self.structs[name]
        if self.parent is not None:
            return self.parent.get_struct_definition(name)
        raise_error(Error('Record', f'Struct "{name}" not declared'))
