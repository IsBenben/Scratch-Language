# *-* encoding: utf-8 *-*
"""
Copyright (c) Copyright 2024 Scratch-Language Developers
https://github.com/IsBenben/Scratch-Language
License under the Apache License, version 2.0
"""

from __future__ import annotations
from tokens import TokenType, tokenize, Token
from nodes import *
from poly import *
from error import Error, raise_error
from records import StructInstanceInfo
from typing import Optional, NoReturn, Any, Callable, TypeVar, Protocol, Generator, Literal
from contextlib import contextmanager
from utils import *
from optimize import Optimizer
import copy

sign_to_english = {
    '+': 'add',
    '-': 'subtract',
    '*': 'multiply',
    '/': 'divide',
    '%': 'mod',
    '>': 'gt',
    '<': 'lt',
    '==': 'equals',
    '!': 'not',
    '||': 'or',
    '&&': 'and',
    '..': 'join',
}
inverse_sign = {
    '!=': '==',
    '<': '>=',
    '<=': '>',
    '==': '!=',
    '>': '<=',
    '>=': '<',
}

# Must use string?
ClassInfo = type | tuple['ClassInfo', ...]

# TODO: Change type of "value"
T = TypeVar('T', bound=list)
def extend_or_append(list_: T, value: T | Any) -> T:
    if isinstance(value, list):
        list_.extend(value)
    else:
        list_.append(value)
    return list_

class Record:
    def __init__(self, block: list[Statement], parent: Record | None = None):
        self.block = block
        self.variables: dict[str, VariableDeclaration] = {}
        self.functions: dict[str, FunctionDeclaration] = {}
        self.structs: dict[str, StructDefinition] = {}
        self.struct_instances: dict[str, StructInstanceInfo] = {}
        self.namespaces: dict[str, Record] = {}
        self.parent: Record | None = parent
    
    def variable_declaration(self, name: str, *args, **kwargs):
        result = VariableDeclaration(name, *args, **kwargs)
        self.variables[name] = result
        return result
    
    def function_declaration(self, name: str, *args, **kwargs):
        result = FunctionDeclaration(name, *args, **kwargs)
        self.functions[name] = result
        return result

    def struct_declaration(self, name: str, struct_def: StructDefinition):
        self.structs[name] = struct_def
    
    # TODO: implement namespaces
    def namespace_append(self, name: str, record: Record):
        if name in self.namespaces:
            raise_error(Error('Parse', f'Namespace "{name}" already exists'))
        self.namespaces[name] = record

    def resolve(self, name: str) -> VariableDeclaration | FunctionDeclaration | Macro | StructDefinition | None:
        # Check error in interpret, not in parse,
        # unless it's a macro or a namespace (it's only exists in parse)
        if name in self.variables:
            return self.variables[name]
        if name in self.functions:
            return self.functions[name]
        if name in self.structs:
            return self.structs[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None

    def resolve_struct(self, name: str) -> StructDefinition | None:
        """Resolve a struct type definition"""
        if name in self.structs:
            return self.structs[name]
        if self.parent is not None:
            return self.parent.resolve_struct(name)
        return None

class SupportBody(Protocol):
    body: list[Statement]
T_BODY = TypeVar('T_BODY', bound=SupportBody)
COMPREHENSION_ELEMENTS_TYPE = list[
    tuple[Literal['if'], Expression]
    | tuple[Literal['for'], Identifier, Identifier, ListIdentifier]
]

class Parser:
    def parse(self, tokens: str | list[Token]) -> Program:
        self.record: Record | None = None
        self.no_new_record: Block | None = None
        if isinstance(tokens, str):
            tokens = tokenize(tokens)
        parsed = self.parse_program(tokens)
        if not get_args().nooptimize:
            result = Optimizer().visit(parsed)
            if result is not None:
                assert isinstance(result, Program)
                parsed = result
        return parsed
    
    def eat(self, tokens: list[Token], type: Optional[TokenType] = None) -> Token:
        if type is None:
            return tokens.pop(0)
        if tokens[0].type == type:
            return tokens.pop(0)
        raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected {type}'))
    
    @contextmanager
    def new_record(self, block_type: type[T_BODY], check_no_new_record: bool = False) -> Generator[T_BODY, None, None]:
        if check_no_new_record and self.no_new_record is not None:
            assert block_type is Block
            no_new_record = self.no_new_record
            self.no_new_record = None
            yield no_new_record  # type: ignore[misc]
            return None
        block_like = block_type()
        old_record = self.record
        self.record = Record(block_like.body, old_record)
        yield block_like
        self.record = old_record

    def parse_program(self, tokens: list[Token]) -> Program:
        with self.new_record(Program) as program:
            while tokens[0].type != TokenType.EOF:
                statement = self.parse_statement(tokens)
                if statement is not None:
                    extend_or_append(program.body, statement)
            return program
    
    def parse_block(self, tokens: list[Token]) -> Block:
        assert self.record

        self.eat(tokens, TokenType.BLOCK_START)
        with self.new_record(Block, check_no_new_record=True) as block:
            while tokens[0].type != TokenType.BLOCK_END:
                statement = self.parse_statement(tokens)
                if statement is not None:
                    extend_or_append(block.body, statement)
            self.eat(tokens, TokenType.BLOCK_END)
        return block

    def parse_statement(self, tokens: list[Token]) -> STATEMENT_TYPE:
        assert self.record is not None

        result: STATEMENT_TYPE

        # Special case
        if tokens[0].type == TokenType.STATEMENT_END:
            result = None
        elif tokens[0].type == TokenType.BLOCK_START:
            result = self.parse_block(tokens)
        elif len(tokens) >= 4 and tokens[0].type == TokenType.IDENTIFIER and tokens[1].type == TokenType.OPERATOR and tokens[1].value == '.' and tokens[3].type == TokenType.ASSIGNMENT:
            # Member assignment: a.x = value
            result = self.parse_member_assignment(tokens)
        elif len(tokens) >= 2 and tokens[1].type == TokenType.ASSIGNMENT:
            result = self.parse_assignment(tokens)
        
        # Keywords sign
        elif tokens[0].type == TokenType.KEYWORD:
            keyword = tokens[0].value
            if keyword in ['var', 'const', 'array']:
                result = self.parse_assignment(tokens)
            if keyword == 'struct':
                # Distinguish between struct definition and struct variable declaration
                # struct Point { ... }  -> definition (BLOCK_START after name)
                # struct Point a = ...  -> variable declaration (IDENTIFIER after name)
                if len(tokens) >= 3 and tokens[2].type == TokenType.BLOCK_START:
                    result = self.parse_struct_definition(tokens)
                else:
                    result = self.parse_assignment(tokens)
            if keyword == 'if':
                result = self.parse_if_statement(tokens)
            if keyword in ['while', 'until']:
                result = self.parse_repeat_statement(tokens)
            if keyword == 'function':
                result = self.parse_function_declaration(tokens)
            if keyword == 'clone':
                result = self.parse_clone_statement(tokens)
            if keyword == 'delete':
                result = self.parse_delete(tokens)
            if keyword == 'for':
                result = self.parse_for_statement(tokens)
            if keyword == 'return':
                result = self.parse_return_statement(tokens)
        
        # Others: an expression
        else:
            result = self.parse_join_expression(tokens)
            self.eat(tokens, TokenType.STATEMENT_END)
        
        while tokens[0].type == TokenType.STATEMENT_END:
            self.eat(tokens)
        self.no_new_record = None
        return result
    
    # Deprecated!
    # def parse_expression(self, tokens: list[Token]) -> Expression:
    #     if len(tokens) >= 2 and tokens[1].type == TokenType.COMPARE:
    #         if tokens[1].value in ['>=', '<=']:
    #             return self.parse_comparison_expression(tokens)
    #     return self.parse_join_expression(tokens)
    
    def parse_and_expression(self, tokens: list[Token]) -> Expression:
        return self._parse_expression(tokens, ['&&'], self.parse_or_expression)

    def parse_or_expression(self, tokens: list[Token]) -> Expression:
        return self._parse_expression(tokens, ['||'], self.parse_comparison_expression)

    def parse_comparison_expression(self, tokens: list[Token]) -> Expression | NoReturn:
        inverse = False
        if tokens[0].type == TokenType.OPERATOR and tokens[0].value == '!':
            self.eat(tokens)
            inverse = not inverse
        
        if tokens[0].type == TokenType.LEFT_PAREN:
            self.eat(tokens)  # eat TokenType.LEFT_PAREN
            comparison_expression = self.parse_and_expression(tokens)
            self.eat(tokens, TokenType.RIGHT_PAREN)
        elif tokens[0].type == TokenType.KEYWORD:
            if tokens[0].value in ['true', 'false']:
                boolean = self.eat(tokens).value == 'true'
                if inverse:
                    boolean = not boolean
                return create_boolean(boolean)
            elif tokens[0].value == 'if':
                result = self.parse_if_expression_and(tokens)
                # Identifier is a reporter block
                # Convert to a boolean block instead
                if inverse:
                    comparison_expression = FunctionCall('operator_' + sign_to_english['=='], [
                        result,
                        String('false')
                    ])
                else:
                    comparison_expression = FunctionCall('operator_' + sign_to_english['=='], [
                        result,
                        String('true')
                    ])
                inverse = False
            else:
                raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected keyword "true", "if", or "false"'))
        else:
            left = self.parse_join_expression(tokens)
            if isinstance(left, ListIdentifier):
                raise_error(Error('Parse', f'Cannot compare list "{left.name}" with another expression'))
            operator = self.eat(tokens, TokenType.COMPARE).value
            right = self.parse_join_expression(tokens)
            if isinstance(right, ListIdentifier):
                raise_error(Error('Parse', f'Cannot compare list "{right.name}" with another expression'))
            if operator in ['in', 'contains']:
                if operator == 'in':
                    left, right = right, left  # Swap left and right
                comparison_expression = FunctionCall('operator_contains', [left, right])
            else:
                if operator in ['>=', '<=', '!=']:
                    operator = inverse_sign[operator]
                    inverse = not inverse
                comparison_expression = FunctionCall('operator_' + sign_to_english[operator], [left, right])
        
        if inverse:
            return FunctionCall('operator_' + sign_to_english['!'], [comparison_expression])
        return comparison_expression

    def _parse_expression(self, tokens: list[Token], operators: list[str], next_level: Callable[[list[Token]], Expression]) -> Expression:
        left = next_level(tokens)
        while tokens[0].type == TokenType.OPERATOR and tokens[0].value in operators:
            operator = self.eat(tokens).value
            right = next_level(tokens)
            is_array = isinstance(right, ListIdentifier)
            if is_array != isinstance(left, ListIdentifier):
                raise_error(Error('Parse', f'Cannot use operator "{operator}" with different types'))
            if is_array:
                if operator == '+' or operator == '..':
                    assert self.record is not None

                    result = ListIdentifier('')
                    result.name = generate_id(('array', 'join', result))
                    index = Identifier(generate_id(('array', 'index', result)))
                    # # Pseudo Code:
                    # result = []
                    # index = 0
                    # for _ in range(len(left)):
                    #     index += 1
                    #     result.append(left[i]) # Scratch lists are 1-indexed
                    # index = 0
                    # for _ in range(len(right)):
                    #     index += 1
                    #     result.append(right[i])
                    self.record.block.extend([
                        self.record.variable_declaration(result.name, False, True),
                        self.record.variable_declaration(index.name, False, False),
                        FunctionCall('data_setvariableto', [index, Number(0)]),
                        FunctionCall('control_repeat', [
                            FunctionCall('data_lengthoflist', [left]),
                            Block([
                                FunctionCall('data_changevariableby', [index, Number(1)]),
                                FunctionCall('data_addtolist', [result, FunctionCall('data_itemoflist', [left, index])])
                            ])
                        ]),
                        FunctionCall('data_setvariableto', [index, Number(0)]),
                        FunctionCall('control_repeat', [
                            FunctionCall('data_lengthoflist', [right]),
                            Block([
                                FunctionCall('data_changevariableby', [index, Number(1)]),
                                FunctionCall('data_addtolist', [result, FunctionCall('data_itemoflist', [right, index])])
                            ])
                        ]),
                    ])
                    left = result
                else:
                    raise_error(Error('Parse', f'Cannot use operator "{operator}" with two arrays'))
            else:  # is not array
                left = FunctionCall('operator_' + sign_to_english[operator], [left, right])
        return left

    def parse_join_expression(self, tokens: list[Token]) -> Expression:
        assert self.record is not None

        left = self._parse_expression(tokens, ['..'], self.parse_additive_expression)
        if tokens[0].type == TokenType.OPERATOR and tokens[0].value == '->':
            if isinstance(left, ListIdentifier):
                raise_error(Error('Parse', 'Cannot use "->" operator with array'))
            self.eat(tokens)  # eat TokenType.OPERATOR
            right = self.parse_join_expression(tokens)
            if isinstance(right, ListIdentifier):
                raise_error(Error('Parse', 'Cannot use "->" operator with array'))
            
            # # Pseudo Code:
            # result = []
            # i = left
            # while i <= right:
            #    result.append(i)
            #    i += 1
            result = ListIdentifier('')
            result.name = generate_id(('array', 'range', result))
            index = Identifier(generate_id(('array', 'index', result)))
            self.record.block.extend([
                self.record.variable_declaration(result.name, False, True),
                self.record.variable_declaration(index.name, False, False),
                FunctionCall('data_deletealloflist', [result]),
                FunctionCall('data_setvariableto', [index, left]),
                FunctionCall('control_repeat_until', [
                    FunctionCall('operator_gt', [index, right]),
                    Block([
                        FunctionCall('data_addtolist', [result, index]),
                        FunctionCall('data_changevariableby', [index, Number(1)]),
                    ])
                ]),
            ])
            left = result
        return left

    def parse_additive_expression(self, tokens: list[Token]) -> Expression:
        return self._parse_expression(tokens, ['+', '-'], self.parse_multiplicative_expression)

    def parse_multiplicative_expression(self, tokens: list[Token]) -> Expression:
        return self._parse_expression(tokens, ['*', '/', '%'], self.parse_power_expression)

    def parse_power_expression(self, tokens: list[Token]) -> Expression:
        left = self.parse_subscript_expression(tokens)
        if tokens[0].type == TokenType.OPERATOR and tokens[0].value == '**':
            self.eat(tokens)
            right = self.parse_power_expression(tokens)
            if isinstance(left, ListIdentifier) or isinstance(right, ListIdentifier) :
                raise_error(Error('Parse', f'Cannot use operator "**" with array(s)'))
            # e^(ln(left)*right)
            left = FunctionCall('operator_mathop', [String('e ^'),
                FunctionCall('operator_' + sign_to_english['*'], [
                    FunctionCall('operator_mathop', [String('ln'), left]),
                    right
                ])
            ])
        return left
    
    def parse_subscript_expression(self, tokens: list[Token]) -> Expression | NoReturn:
        left = self.parse_factor(tokens)
        item_of_list = None
        if tokens[0].type == TokenType.SUBSCRIPT_LEFT:
            self.eat(tokens)  # eat TokenType.SUBSCRIPT_LEFT
            index = self.parse_join_expression(tokens)
            self.eat(tokens, TokenType.SUBSCRIPT_RIGHT)
            if isinstance(left, ListIdentifier):
                item_of_list = [left, index]
                # "list()" copy the list to fix mypy error
                # https://mypy.readthedocs.io/en/stable/common_issues.html#invariance-vs-covariance
                left = FunctionCall('data_itemoflist', list(item_of_list))
            else:
                left = FunctionCall('operator_letter_of', [left, index])
        if tokens[0].type == TokenType.ASSIGNMENT:
            if not item_of_list:
                raise_error(Error('Parse', 'Cannot set item of non-array'))
            if self.eat(tokens).value != '=':
                raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected "=" after array set item'))
            expression = self.parse_join_expression(tokens)
            left = FunctionCall('data_replaceitemoflist', list([*item_of_list, expression]))
        return left

    def parse_function_call(self, tokens: list[Token]) -> FunctionCall:
        name = self.parse_identifier(tokens).name
        params = []
        self.eat(tokens, TokenType.LEFT_PAREN)
        if tokens[0].type != TokenType.RIGHT_PAREN:
            params.append(self.parse_join_expression(tokens))
            while tokens[0].type == TokenType.COMMA:
                self.eat(tokens)  # eat TokenType.COMMA   
                params.append(self.parse_join_expression(tokens))
        self.eat(tokens, TokenType.RIGHT_PAREN)
        return FunctionCall(name, list(params), always_builtin=False)

    def parse_identifier(self, tokens: list[Token], force_array=False) -> Identifier:
        assert self.record is not None

        if tokens[0].type == TokenType.IDENTIFIER:
            name = self.eat(tokens).value
            variable = self.record.resolve(name)
            if (isinstance(variable, VariableDeclaration) and variable.is_array) or force_array:
                return ListIdentifier(name)
            return Identifier(name)
        raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected an identifier (letters, "_", or numbers (not start))'))

    def parse_array(self, tokens: list[Token]) -> ListIdentifier:
        assert self.record is not None

        name = ListIdentifier('')
        name.name = generate_id(('array', 'literal', name))
        self.eat(tokens, TokenType.SUBSCRIPT_LEFT)
        self.record.block.append(self.record.variable_declaration(name.name, False, True))
        self.record.block.append(FunctionCall('data_deletealloflist', [name]))
        if tokens[0].type != TokenType.SUBSCRIPT_RIGHT:
            if tokens[0].type == TokenType.KEYWORD:
                name = self._parse_array_comprehension(tokens, name)
            else:
                self.record.block.append(FunctionCall('data_addtolist', [name, self.parse_join_expression(tokens)]))
                while tokens[0].type == TokenType.COMMA:
                    self.eat(tokens)  # eat TokenType.COMMA
                    self.record.block.append(FunctionCall('data_addtolist', [name, self.parse_join_expression(tokens)]))
        self.eat(tokens, TokenType.SUBSCRIPT_RIGHT)
        return name

    def _parse_array_comprehension(self, tokens: list[Token], name: ListIdentifier) -> ListIdentifier:
        assert self.record is not None

        # Example: [for (i = arr) if (i % 2 == 0) (i)]
        elements: COMPREHENSION_ELEMENTS_TYPE = []
        while tokens[0].type == TokenType.KEYWORD:
            token = self.eat(tokens)  # eat TokenType.KEYWORD
            self.eat(tokens, TokenType.LEFT_PAREN)
            if token.value == 'if':
                condition = self.parse_comparison_expression(tokens)
                elements.append(('if', condition))
            elif token.value == 'for':
                var = self.parse_identifier(tokens)
                index = Identifier(generate_id(('for_each', var)))
                assignment = self.eat(tokens, TokenType.ASSIGNMENT)
                if assignment.value != '=':
                    raise_error(Error('Parse', f'Unexpected token "{assignment.desc}", expected "="'))
                sequence = self.parse_join_expression(tokens)
                if not isinstance(sequence, ListIdentifier):
                    raise_error(Error('Parse', f'Expected a list identifier'))
                elements.append(('for', var, index, sequence))
            else:
                raise_error(Error('Parse', f'Unexpected token "{token.desc}", expected "if" or "for"'))
            self.eat(tokens, TokenType.RIGHT_PAREN)

        body = FunctionCall('data_addtolist', [
            name,
            self.parse_join_expression(tokens)
        ])
        declarations: list[VariableDeclaration] = []
        for element in reversed(elements):
            type, *rest = element
            if type == 'for':
                var, index, sequence = rest  # type: ignore[assignment]
                assert isinstance(var, Identifier) and isinstance(index, Identifier) and isinstance(sequence, ListIdentifier)
                body = poly_foreach(var=var, index=index, sequence=sequence, body=Block(body))  # type: ignore[assignment]
                declarations.append(self.record.variable_declaration(var.name, False, False))
                declarations.append(self.record.variable_declaration(index.name, False, False))
            elif type == 'if':
                condition, = rest
                body = FunctionCall('control_if', [condition, Block(body)])
            else:
                assert False

        self.record.block.append(poly_concat_blocks(Block(list(declarations)), Block(body)))
        return name

    def parse_assignment(self, tokens: list[Token]) -> FunctionCall | VariableDeclaration | list[Statement] | Block | NoReturn:
        assert self.record is not None
        
        is_declare = False
        is_array = False
        struct_type: StructDefinition | None = None
        
        if tokens[0].type == TokenType.KEYWORD:
            if tokens[0].value in ['const', 'var', 'array']:
                is_declare = True
                is_const = tokens[0].value == 'const'
                is_array = tokens[0].value == 'array'
                self.eat(tokens)  # eat TokenType.KEYWORD
            elif tokens[0].value == 'struct':
                # struct Point a = (1, 2);
                is_declare = True
                is_const = False
                is_array = False
                self.eat(tokens)  # eat 'struct' keyword
                # Next token is the struct type name
                struct_name_token = tokens[0]
                if struct_name_token.type != TokenType.IDENTIFIER:
                    raise_error(Error('Parse', f'Unexpected token "{struct_name_token.desc}", expected struct type name'))
                potential_struct = self.record.resolve_struct(struct_name_token.value)
                if potential_struct is None:
                    raise_error(Error('Parse', f'Struct "{struct_name_token.value}" not declared'))
                struct_type = potential_struct
                self.eat(tokens)  # eat struct type name
            else:
                raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected "var", "const", "array", "struct" or an identifier'))
        elif tokens[0].type == TokenType.IDENTIFIER:
            # Check if this is a struct type declaration
            potential_struct = self.record.resolve_struct(tokens[0].value)
            if potential_struct is not None:
                struct_type = potential_struct
                is_declare = True
                is_const = False
                is_array = False
                self.eat(tokens)  # eat struct type name
        
        identifier = self.parse_identifier(tokens, is_array)
        if tokens[0].type != TokenType.ASSIGNMENT:  # No assignment
            if not is_declare:
                # Example: NOT_DECLARED = 1;
                raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected an assignment or a variable declaration'))
            if is_const:
                # Example: const SOME_CONST;
                raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected an assignment on a constant variable'))
            # Example: var SOME_VAR;
            return self.record.variable_declaration(identifier.name, False, is_array)
        if is_declare and tokens[0].value != '=':
            raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected "=" after variable declaration'))
        assignment_node = self.eat(tokens)  # eat TokenType.ASSIGNMENT
        
        # For struct type declarations, parse init args directly: struct Point a = (1, 2)
        if struct_type is not None:
            init_args: list[Expression] = []
            if tokens[0].type == TokenType.LEFT_PAREN:
                self.eat(tokens)  # eat '('
                if tokens[0].type != TokenType.RIGHT_PAREN:
                    init_args.append(self.parse_join_expression(tokens))
                    while tokens[0].type == TokenType.COMMA:
                        self.eat(tokens)  # eat ','
                        if tokens[0].type == TokenType.RIGHT_PAREN:
                            break  # trailing comma
                        init_args.append(self.parse_join_expression(tokens))
                self.eat(tokens, TokenType.RIGHT_PAREN)  # eat ')'
            else:
                raise_error(Error('Parse', f'Expected "(" for struct initialization'))
            expression = StructLiteral(struct_type.name, init_args)
        else:
            expression = self.parse_join_expression(tokens)
        self.eat(tokens, TokenType.STATEMENT_END)

        assignment: Block | FunctionCall | list[Statement]
        
        # Handle struct type declaration
        if struct_type is not None:
            if not isinstance(expression, StructLiteral) or expression.struct_name != struct_type.name:
                raise_error(Error('Parse', f'Expected struct literal of type "{struct_type.name}"'))
            
            # Create variables for each instance field
            instance_fields = struct_type.instance_fields
            if len(expression.args) > len(instance_fields):
                raise_error(Error('Parse', f'Too many arguments for struct "{struct_type.name}"'))
            
            result: list[Statement] = []
            
            # Store struct instance info in record
            from records import StructInstanceInfo
            field_names: dict[str, str] = {}
            
            for i, field in enumerate(instance_fields):
                field_var_name = f'{identifier.name}.{field.name}'
                field_var = Identifier(field_var_name)
                
                # Declare each field as a separate variable
                result.append(self.record.variable_declaration(field_var_name, field.is_const, False))
                
                if i < len(expression.args):
                    arg = expression.args[i]
                    field_names[field.name] = field_var_name
                    result.append(FunctionCall('data_setvariableto', [field_var, arg]))
                else:
                    # Use default value
                    if field.default_value is None:
                        raise_error(Error('Parse', f'Missing argument for field "{field.name}" in struct "{struct_type.name}"'))
                    field_names[field.name] = field_var_name
                    result.append(FunctionCall('data_setvariableto', [field_var, field.default_value]))
            
            # Create struct instance info
            instance_info = StructInstanceInfo(
                struct_name=struct_type.name,
                field_names=field_names
            )
            self.record.struct_instances[identifier.name] = instance_info
            
            return result
        
        # Handle regular assignment
        if assignment_node.value == '=':
            if isinstance(expression, ListIdentifier):
                with self.new_record(Block):
                    index = Identifier(generate_id(('array', 'index', identifier)))
                    assignment = Block(
                        [
                            self.record.variable_declaration(index.name, False, False),
                            poly_copy_list(from_=expression, to=identifier, index=index)
                        ]
                    )
            elif isinstance(expression, StructLiteral):
                raise_error(Error('Parse', f'Cannot assign struct literal to existing variable'))
            else:
                assignment = FunctionCall('data_setvariableto', [identifier, expression])
        elif assignment_node.value == '+=':
            if isinstance(expression, ListIdentifier):
                index = Identifier(generate_id(('array', 'index', identifier)))
                assignment = Block([
                    self.record.variable_declaration(index.name, False, False),
                    # Only no "FunctionCall('data_deletealloflist', [identifier]),"
                    FunctionCall('data_setvariableto', [index, Number(0)]),
                    FunctionCall('control_repeat', [
                        FunctionCall('data_lengthoflist', [expression]),
                        Block([
                            FunctionCall('data_changevariableby', [index, Number(1)]),
                            FunctionCall('data_addtolist', [identifier, FunctionCall('data_itemoflist', [expression, index])])
                        ])
                    ]),
                ])
            else:
                assignment = FunctionCall('data_changevariableby', [identifier, expression])
        else:
            if isinstance(expression, ListIdentifier):
                raise_error(Error('Parse', f'Unexpected token "{assignment_node.desc}", expected "=" or "+=" after list assignment'))
            else:
                assignment = FunctionCall('data_setvariableto', [identifier, FunctionCall('operator_' + sign_to_english[assignment_node.value[0]], [identifier, expression])])

        if not is_declare:
            return assignment
        if assignment_node.value != '=':
            raise_error(Error('Parse', f'Unexpected token "{assignment_node.desc}", expected "=" after variable declaration assignment'))
        # Syntactic sugar: var SOME_VAR = 1;
        return [
            self.record.variable_declaration(identifier.name, is_const, is_array),  # var SOME_VAR;
            assignment  # SOME_VAR = 1;
        ]

    def parse_if_statement(self, tokens: list[Token]) -> FunctionCall:
        self.eat(tokens)  # eat TokenType.KEYWORD
        self.eat(tokens, TokenType.LEFT_PAREN)
        condition = self.parse_and_expression(tokens)
        self.eat(tokens, TokenType.RIGHT_PAREN)
        sub_stack = Block(self.parse_statement(tokens))
        if tokens[0].type == TokenType.KEYWORD:
            if tokens[0].value == 'else':
                self.eat(tokens)  # eat TokenType.KEYWORD
                sub_stack2 = Block(self.parse_statement(tokens))
                return FunctionCall('control_if_else', [condition, sub_stack, sub_stack2])
        return FunctionCall('control_if', [condition, sub_stack])

    def _parse_if_expression(self, tokens: list[Token], next_level: Callable[[list[Token]], Expression]) -> Identifier:
        assert self.record

        self.eat(tokens)  # eat TokenType.KEYWORD
        self.eat(tokens, TokenType.LEFT_PAREN)
        condition = self.parse_and_expression(tokens)
        self.eat(tokens, TokenType.RIGHT_PAREN)
        with self.new_record(Block) as sub_stack:
            value1 = next_level(tokens)
        if self.eat(tokens, TokenType.KEYWORD).value != 'else':
            raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected "else" after if expression'))
        with self.new_record(Block) as sub_stack2:
            value2 = next_level(tokens)
        
        is_array = isinstance(value1, ListIdentifier)
        if is_array != isinstance(value2, ListIdentifier):
            raise_error(Error('Parse', f'Expected same type of value in if expression'))
        result: Identifier
        if is_array:
            result = ListIdentifier('')
            result.name = generate_id(('if_expression', result))
            index = Identifier('')
            index.name = generate_id(('array', 'if_expression', result))
            self.record.block.extend([
                self.record.variable_declaration(result.name, False, True),
                self.record.variable_declaration(index.name, False, False)
            ])
            sub_stack.body.append(Block(poly_copy_list(from_=value1, to=result, index=index)))
            sub_stack2.body.append(Block(poly_copy_list(from_=value2, to=result, index=index)))
        else:
            result = Identifier('')
            result.name = generate_id(('if_expression', result))
            self.record.block.append(
                self.record.variable_declaration(result.name, False, False)
            )
            sub_stack.body.append(FunctionCall('data_setvariableto', [result, value1]))
            sub_stack2.body.append(FunctionCall('data_setvariableto', [result, value2]))

        self.record.block.append(FunctionCall('control_if_else', [condition, sub_stack, sub_stack2]))
        return result

    def parse_if_expression_join(self, tokens: list[Token]) -> Identifier:
        return self._parse_if_expression(tokens, self.parse_join_expression)
    
    def parse_if_expression_and(self, tokens: list[Token]) -> Identifier:
        return self._parse_if_expression(tokens, self.parse_and_expression)

    def parse_repeat_statement(self, tokens: list[Token]) -> Block:
        mode = self.eat(tokens).value  # eat TokenType.KEYWORD, "while" or "until"
        self.eat(tokens, TokenType.LEFT_PAREN)
        with self.new_record(Block) as condition_record:
            condition = self.parse_and_expression(tokens)
        if mode == 'while':
            condition = FunctionCall('operator_' + sign_to_english['!'], [condition])
        self.eat(tokens, TokenType.RIGHT_PAREN)
        sub_stack = Block(self.parse_statement(tokens))
        return poly_concat_blocks(
            copy.deepcopy(condition_record),
            Block(
                FunctionCall('control_repeat_until', [condition, poly_concat_blocks(
                    sub_stack,
                    poly_filter_non_declaration(condition_record)
                )])
            )
        )

    def parse_function_declaration(self, tokens: list[Token]) -> FunctionDeclaration:
        assert self.record

        attributes = set()
        def parse_attributes() -> set[str]:
            result = set()
            if tokens[0].type == TokenType.KEYWORD \
                   and tokens[0].value == 'attribute':
                self.eat(tokens)  # eat TokenType.KEYWORD
                self.eat(tokens, TokenType.LEFT_PAREN)  # must have least 1 attribute
                result.add(self.parse_identifier(tokens).name)
                while tokens[0].type == TokenType.COMMA:
                    self.eat(tokens)  # eat TokenType.COMMA
                    result.add(self.parse_identifier(tokens).name)
                self.eat(tokens, TokenType.RIGHT_PAREN)
            # else: pass  # No attributes, return empty set
            return result

        def parse_param() -> tuple[str, str | None]:
            """Parse a single function parameter, returning (param_name, struct_type_or_None)"""
            assert self.record is not None
            struct_type: str | None = None
            if tokens[0].type == TokenType.KEYWORD and tokens[0].value == 'struct':
                self.eat(tokens)  # eat 'struct'
                struct_type = self.parse_identifier(tokens).name
                if self.record.resolve_struct(struct_type) is None:
                    raise_error(Error('Parse', f'Struct "{struct_type}" not declared'))
            param_name = self.parse_identifier(tokens).name
            return param_name, struct_type

        self.eat(tokens)  # eat TokenType.KEYWORD
        attributes |= parse_attributes()
        with self.new_record(Block) as block:
            self.no_new_record = block
            name = self.parse_identifier(tokens).name
            attributes |= parse_attributes()
            self.eat(tokens, TokenType.LEFT_PAREN)
            params: list[str] = []
            param_types: dict[str, str] = {}
            if tokens[0].type != TokenType.RIGHT_PAREN:
                param_name, struct_type = parse_param()
                params.append(param_name)
                self.record.variable_declaration(param_name, False, False)
                if struct_type is not None:
                    param_types[param_name] = struct_type
                while tokens[0].type == TokenType.COMMA:
                    self.eat(tokens)  # eat TokenType.COMMA
                    param_name, struct_type = parse_param()
                    params.append(param_name)
                    self.record.variable_declaration(param_name, False, False)
                    if struct_type is not None:
                        param_types[param_name] = struct_type
            self.eat(tokens, TokenType.RIGHT_PAREN)
            attributes |= parse_attributes()
            # Parse return type after closing paren
            return_type: str | None = None
            if tokens[0].type == TokenType.KEYWORD:
                if tokens[0].value == 'var':
                    self.eat(tokens)  # eat 'var'
                    return_type = 'var'
                elif tokens[0].value == 'const':
                    self.eat(tokens)  # eat 'const'
                    return_type = None  # no return
                elif tokens[0].value == 'struct':
                    self.eat(tokens)  # eat 'struct'
                    return_type = self.parse_identifier(tokens).name
            sub_stack = Block(self.parse_statement(tokens))
        return FunctionDeclaration(name, params, sub_stack, list(attributes), param_types, return_type)

    def parse_clone_statement(self, tokens: list[Token]) -> Clone:
        self.eat(tokens)  # eat TokenType.KEYWORD
        clone = Block(self.parse_statement(tokens))
        return Clone(clone)

    def parse_delete(self, tokens: list[Token]) -> FunctionCall:
        self.eat(tokens)  # eat TokenType.KEYWORD
        name = self.parse_identifier(tokens)
        if not isinstance(name, ListIdentifier):
            raise_error(Error('Parse', f'Expected a list identifier, got "{name}"'))
        self.eat(tokens, TokenType.SUBSCRIPT_LEFT)
        index = self.parse_join_expression(tokens)
        self.eat(tokens, TokenType.SUBSCRIPT_RIGHT)
        return FunctionCall('data_deleteoflist', [name, index])

    def parse_for_statement(self, tokens: list[Token]) -> Block:
        assert self.record is not None

        self.eat(tokens)  # eat TokenType.KEYWORD
        self.eat(tokens, TokenType.LEFT_PAREN)
        var = self.parse_identifier(tokens)
        index = Identifier(generate_id(('for_each', var)))
        assignment = self.eat(tokens, TokenType.ASSIGNMENT)
        if assignment.value != '=':
            raise_error(Error('Parse', f'Unexpected token "{assignment.desc}", expected "="'))
        sequence = self.parse_join_expression(tokens)
        if not isinstance(sequence, ListIdentifier):
            raise_error(Error('Parse', f'Expected a list identifier'))
        self.eat(tokens, TokenType.RIGHT_PAREN)
        body = Block(self.parse_statement(tokens))
        return Block([
                   self.record.variable_declaration(var.name, False, False),
                   self.record.variable_declaration(index.name, False, False),
                   *poly_foreach(var=var, index=index, sequence=sequence, body=body),
               ])

    def parse_return_statement(self, tokens: list[Token]) -> Return:
        self.eat(tokens)  # eat 'return' keyword
        # Check if there's a return value
        if tokens[0].type == TokenType.STATEMENT_END:
            self.eat(tokens)  # eat statement end
            return Return(None)
        value = self.parse_join_expression(tokens)
        self.eat(tokens, TokenType.STATEMENT_END)
        return Return(value)

    def parse_struct_definition(self, tokens: list[Token]) -> StructDefinition:
        """Parse struct definition like: struct Point { var x,y=0; }"""
        assert self.record is not None
        
        self.eat(tokens)  # eat 'struct' keyword
        struct_name = self.parse_identifier(tokens).name
        self.eat(tokens, TokenType.BLOCK_START)
        
        fields: list[StructField] = []
        while tokens[0].type != TokenType.BLOCK_END:
            # Skip statement ends (newlines, semicolons)
            while tokens[0].type == TokenType.STATEMENT_END:
                self.eat(tokens)
            if tokens[0].type == TokenType.BLOCK_END:
                break
            # Parse field declaration: var x,y=0; or const origin=0;
            if tokens[0].type == TokenType.KEYWORD:
                field_token = self.eat(tokens)  # eat 'var' or 'const'
                is_const = field_token.value == 'const'
                
                # Parse field names (can have multiple: var x,y=0)
                field_names: list[str] = []
                default_values: dict[str, Expression | None] = {}
                
                field_name = self.parse_identifier(tokens).name
                field_names.append(field_name)
                
                # Check if there's a default value or more fields
                while tokens[0].type == TokenType.COMMA:
                    self.eat(tokens)  # eat ','
                    field_name = self.parse_identifier(tokens).name
                    field_names.append(field_name)
                
                # Check for default value
                if tokens[0].type == TokenType.ASSIGNMENT:
                    self.eat(tokens)  # eat '='
                    default_value = self.parse_join_expression(tokens)
                    # Store default value for all fields in this declaration
                    for fn in field_names:
                        default_values[fn] = default_value
                else:
                    # No default value for any field
                    for fn in field_names:
                        default_values[fn] = None
                
                # Create StructField for each field name
                for fn in field_names:
                    fields.append(StructField(fn, is_const, default_values[fn]))
                
                # Eat statement end
                while tokens[0].type == TokenType.STATEMENT_END:
                    self.eat(tokens)
            else:
                raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected "var" or "const"'))
        
        self.eat(tokens, TokenType.BLOCK_END)  # eat '}'
        
        struct_def = StructDefinition(struct_name, fields)
        self.record.struct_declaration(struct_name, struct_def)
        return struct_def

    def parse_struct_literal(self, tokens: list[Token]) -> StructLiteral:
        """Parse struct literal like: Point(1, 2)"""
        assert self.record is not None
        
        struct_name = self.parse_identifier(tokens).name
        
        # Verify struct exists
        if not self.record.resolve_struct(struct_name):
            raise_error(Error('Parse', f'Struct "{struct_name}" not declared'))
        
        self.eat(tokens, TokenType.LEFT_PAREN)
        args: list[Expression] = []
        if tokens[0].type != TokenType.RIGHT_PAREN:
            args.append(self.parse_join_expression(tokens))
            while tokens[0].type == TokenType.COMMA:
                self.eat(tokens)  # eat ','
                # Check for trailing comma
                if tokens[0].type == TokenType.RIGHT_PAREN:
                    break
                args.append(self.parse_join_expression(tokens))
        self.eat(tokens, TokenType.RIGHT_PAREN)
        
        return StructLiteral(struct_name, args)

    def parse_member_assignment(self, tokens: list[Token]) -> FunctionCall:
        """Parse member assignment like: a.x = 2"""
        assert self.record is not None
        
        object_name = self.parse_identifier(tokens).name
        self.eat(tokens)  # eat '.'
        member_name = self.parse_identifier(tokens).name
        assignment_token = self.eat(tokens)  # eat '='
        
        if assignment_token.value != '=':
            raise_error(Error('Parse', f'Unexpected token "{assignment_token.desc}", expected "="'))
        
        expression = self.parse_join_expression(tokens)
        self.eat(tokens, TokenType.STATEMENT_END)
        
        # Generate variable name for the field: object_name.member_name
        field_var_name = f'{object_name}.{member_name}'
        field_var = Identifier(field_var_name)
        
        return FunctionCall('data_setvariableto', [field_var, expression])

    def parse_member_access(self, tokens: list[Token], object_name: str) -> MemberAccess:
        """Parse member access like: a.x"""
        self.eat(tokens)  # eat '.'
        member_name = self.parse_identifier(tokens).name
        return MemberAccess(object_name, member_name)

    def parse_factor(self, tokens: list[Token]) -> Expression:
        assert self.record is not None

        multiplier = 1
        has_sign = False
        while tokens[0].type == TokenType.OPERATOR and tokens[0].value in ['+', '-']:
            has_sign = True
            if self.eat(tokens).value == '-':
                multiplier *= -1
        factor: Expression | None = None

        if tokens[0].type == TokenType.INTEGER:
            value = self.eat(tokens).value  # eat TokenType.INTEGER
            base = 10
            if value.startswith('0') and value != '0':
                # 0o, 0b, 0x
                letter_to_base = {
                    'b': 2,
                    'o': 8,
                    'x': 16
                }
                base = letter_to_base[value[1]]
                value = value[2:]
            # Multiply on compiling
            factor = Number(int(value, base) * multiplier)
            multiplier = 1
            has_sign = False
        elif tokens[0].type == TokenType.FLOAT:
            value = self.eat(tokens).value  # eat TokenType.FLOAT
            if value.endswith('.'):
                value += '0'
            if value.startswith('.'):
                value = '0' + value
            factor = Number(float(value) * multiplier)
            multiplier = 1
            has_sign = False
        elif tokens[0].type == TokenType.LEFT_PAREN:
            self.eat(tokens)  # eat TokenType.LEFT_PAREN
            expression = self.parse_join_expression(tokens)
            self.eat(tokens, TokenType.RIGHT_PAREN)
            factor = expression
        elif tokens[0].type == TokenType.SUBSCRIPT_LEFT:
            return self.parse_array(tokens)
        elif tokens[0].type == TokenType.STRING:
            factor = String(self.eat(tokens).value)  # eat TokenType.STRING
        elif len(tokens) >= 2 and tokens[0].type == TokenType.IDENTIFIER and tokens[1].type == TokenType.LEFT_PAREN:
            # Check if this is a struct literal
            struct_name = tokens[0].value
            if self.record.resolve_struct(struct_name):
                factor = self.parse_struct_literal(tokens)
            else:
                factor = self.parse_function_call(tokens)
        elif tokens[0].type == TokenType.IDENTIFIER:
            factor = self.parse_identifier(tokens)
            # Check for member access (e.g., a.x)
            if tokens[0].type == TokenType.OPERATOR and tokens[0].value == '.':
                if isinstance(factor, Identifier) and not isinstance(factor, ListIdentifier):
                    object_name = factor.name
                    factor = self.parse_member_access(tokens, object_name)
        elif tokens[0].type == TokenType.KEYWORD and tokens[0].value == 'if':
            factor = self.parse_if_expression_join(tokens)
        else:  # No any factor found
            raise_error(Error('Parse', f'Unexpected token "{tokens[0].desc}", expected a factor'))
        
        assert factor is not None
        if not has_sign:
            return factor
        return FunctionCall('operator_' + sign_to_english['*'], [factor, Number(multiplier)])
