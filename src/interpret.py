# *-* encoding: utf-8 *-*
"""
Copyright (c) Copyright 2024 Scratch-Language Developers
https://github.com/IsBenben/Scratch-Language
License under the Apache License, version 2.0
"""

from dataclasses import dataclass
from error import Error, raise_error
from nodes import NodeVisitor, FunctionDeclaration, StructDefinition, Identifier
from records import Record
from typing import Optional, Literal
from utils import generate_id
from values import *
import json
import math
import os

def json_with_settings(dump_fn, *args, **kwargs):
    return dump_fn(*args, **kwargs, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

folder = os.path.dirname(__file__)
PRO = 'procedure_'

@dataclass
class Input:
    name: str
    type: Literal['normal', 'boolean', 'block', 'shadow'] = 'normal'
    required: bool = True

SCRATCH_EXTENSION = Literal['music', 'pen', 'videoSensing', 'text2speech', 'translate']

@dataclass
class BlockType:
    inputs: tuple[Input, ...] = ()
    fields: tuple[Input, ...] = ()
    shadow: bool = False
    extensions: tuple[SCRATCH_EXTENSION, ...] = ()

    def __init__(self, inputs: tuple[Input | str, ...]=(), fields: tuple[Input | str, ...]=(), shadow: bool=False, extensions: tuple[SCRATCH_EXTENSION, ...]=()):
        _process = lambda x: tuple(map(lambda y: (Input(y) if not isinstance(y, Input) else y), x))
        self.inputs = _process(inputs)
        self.fields = _process(fields)
        self.shadow = shadow
        self.extensions = extensions
    
    @property
    def required_arguments_count(self):
        _process = lambda x: len(list(filter(lambda y: y.required, x)))
        return _process(self.fields) + _process(self.inputs)

BLOCK_TYPES: dict[str, BlockType] = {
    'control_create_clone_of': BlockType(inputs=(Input(name='CLONE_OPTION', type='shadow'),)),
    'control_create_clone_of_menu': BlockType(fields=('CLONE_OPTION',), shadow=True),
    'control_delete_this_clone': BlockType(),
    'control_forever': BlockType(inputs=(Input(name='SUBSTACK', type='block', required=False),)),
    'control_if': BlockType(inputs=(Input(name='CONDITION', type='boolean'),
                                    Input(name='SUBSTACK', type='block', required=False))),
    'control_if_else': BlockType(inputs=(Input(name='CONDITION', type='boolean'),
                                         Input(name='SUBSTACK', type='block', required=False),
                                         Input(name='SUBSTACK2', type='block', required=False))),
    'control_repeat': BlockType(inputs=(Input(name='TIMES'),
                                        Input(name='SUBSTACK', type='block', required=False))),
    'control_repeat_until': BlockType(inputs=(Input(name='CONDITION', type='boolean'),
                                              Input(name='SUBSTACK', type='block', required=False))),
    'control_stop': BlockType(fields=('STOP_OPTION',)),
    'control_wait': BlockType(inputs=('DURATION',)),
    'data_addtolist': BlockType(inputs=('ITEM',), fields=('LIST',)),
    'data_changevariableby': BlockType(inputs=('VALUE',), fields=('VARIABLE',)),
    'data_deletealloflist': BlockType(fields=('LIST',)),
    'data_deleteoflist': BlockType(inputs=('INDEX',), fields=('LIST',)),
    'data_itemoflist': BlockType(inputs=('INDEX',), fields=('LIST',)),
    'data_lengthoflist': BlockType(fields=('LIST',)),
    'data_replaceitemoflist': BlockType(inputs=('INDEX', 'ITEM'), fields=('LIST',)),
    'data_setvariableto': BlockType(inputs=('VALUE',), fields=('VARIABLE',)),
    'looks_say': BlockType(inputs=('MESSAGE',)),
    'looks_sayforsecs': BlockType(inputs=('MESSAGE', 'SECS')),
    'looks_think': BlockType(inputs=('MESSAGE',)),
    'looks_thinkforsecs': BlockType(inputs=('MESSAGE', 'SECS')),
    'motion_changexby': BlockType(inputs=('DX',)),
    'motion_changeyby': BlockType(inputs=('DY',)),
    'motion_direction': BlockType(),
    'motion_glidesecstoxy': BlockType(inputs=('SECS', 'X', 'Y')),
    'motion_gotoxy': BlockType(inputs=('X', 'Y')),
    'motion_ifonedgebounce': BlockType(),
    'motion_movesteps': BlockType(inputs=('STEPS',)),
    'motion_pointindirection': BlockType(inputs=('DIRECTION',)),
    'motion_setx': BlockType(inputs=('X',)),
    'motion_sety': BlockType(inputs=('Y',)),
    'motion_turnleft': BlockType(inputs=('DEGREES',)),
    'motion_turnright': BlockType(inputs=('DEGREES',)),
    'motion_xposition': BlockType(),
    'motion_yposition': BlockType(),
    'operator_add': BlockType(inputs=('NUM1', 'NUM2')),
    'operator_and': BlockType(inputs=(Input(name='OPERAND1', type='boolean'),
                                      Input(name='OPERAND2', type='boolean'))),
    'operator_contains': BlockType(inputs=('STRING1', 'STRING2')),
    'operator_divide': BlockType(inputs=('NUM1', 'NUM2')),
    'operator_equals': BlockType(inputs=('OPERAND1', 'OPERAND2')),
    'operator_gt': BlockType(inputs=('OPERAND1', 'OPERAND2')),
    'operator_join': BlockType(inputs=('STRING1', 'STRING2')),
    'operator_letter_of': BlockType(inputs=('STRING', 'LETTER')),
    'operator_lt': BlockType(inputs=('OPERAND1', 'OPERAND2')),
    'operator_mod': BlockType(inputs=('NUM1', 'NUM2')),
    'operator_multiply': BlockType(inputs=('NUM1', 'NUM2')),
    'operator_not': BlockType(inputs=(Input(name='OPERAND', type='boolean', required=False),)),
    'operator_or': BlockType(inputs=(Input(name='OPERAND1', type='boolean'),
                                     Input(name='OPERAND2', type='boolean'))),
    'operator_round': BlockType(inputs=('NUM',)),
    'operator_random': BlockType(inputs=('FROM', 'TO')),
    'operator_subtract': BlockType(inputs=('NUM1', 'NUM2')),
    'operator_mathop': BlockType(inputs=('NUM',), fields=('OPERATOR',)),
    'operator_length': BlockType(inputs=('STRING',)),
    'pen_changePenSizeBy': BlockType(inputs=('SIZE',), extensions=('pen',)),
    'pen_clear': BlockType(extensions=('pen',)),
    'pen_penDown': BlockType(extensions=('pen',)),
    'pen_penUp': BlockType(extensions=('pen',)),
    'pen_setPenColorToColor': BlockType(inputs=('COLOR',), extensions=('pen',)),
    'pen_setPenSizeTo': BlockType(inputs=('SIZE',), extensions=('pen',)),
    'pen_stamp': BlockType(extensions=('pen',)),
    'sensing_answer': BlockType(),
    'sensing_dayssince2000': BlockType(),
    'sensing_resettimer': BlockType(),
    'sensing_timer': BlockType(),
    'sensing_askandwait': BlockType(inputs=('QUESTION',)),
    'sensing_loudness': BlockType(),
    'music_playNoteForBeats': BlockType(inputs=('NOTE', 'BEATS')),
    'sound_setvolumeto': BlockType(inputs=('VOLUME',)),
    'sound_changevolumeby': BlockType(inputs=('VOLUME',)),
    'sound_volume': BlockType(),
    'music_playDrumForBeats': BlockType(inputs=('DRUM', 'BEATS',)),
    'music_setTempo': BlockType(inputs=('TEMPO',)),
    'music_changeTempo': BlockType(inputs=('TEMPO',)),
    'music_getTempo': BlockType(inputs=()),
    'music_setInstrument': BlockType(inputs=('INSTRUMENT',)),
}

TOP_LEVEL_GAP = 300

class Interpreter(NodeVisitor):
    def __init__(self) -> None:
        self.record = Record()
        self.project: dict = json.load(open(os.path.join(folder, 'template.json'), encoding='utf-8'))
        self.blocks: dict[str, dict] = self.project['targets'][2]['blocks']
        self.variables: dict[str, list[str]] = self.project['targets'][0]['variables']
        self.lists: dict[str, list[str | list]] = self.project['targets'][0]['lists']
        self.extensions: list[SCRATCH_EXTENSION] = self.project['extensions']
        self.parent_function: Optional[FunctionDeclaration] = None
        self.current_function_return_var: Optional[str] = None  # return variable id for current function
        self.pending_blocks: list[str] = []  # blocks to link into chain before next statement
        self.struct_defs: dict[str, StructDefinition] = {}
        self.clone_variable = generate_id(('variable', 'clone', None))
        self.project['targets'][1]['variables'][self.clone_variable] = [self.clone_variable, '[NOT ASSIGNED]']
        self.block_x = 0
    
    def _expand_struct_params(self, node: FunctionDeclaration) -> list[str]:
        """Expand struct-typed params into individual field params.
        e.g. struct Vector vec -> vec.x, vec.y (only var fields, not const)
        """
        expanded: list[str] = []
        for arg_name in node.args:
            if arg_name in node.param_types:
                struct_name = node.param_types[arg_name]
                if struct_name not in self.struct_defs:
                    raise_error(Error('Interpret', f'Struct "{struct_name}" not declared'))
                struct_def = self.struct_defs[struct_name]
                for field in struct_def.instance_fields:
                    expanded.append(f'{arg_name}.{field.name}')
            else:
                expanded.append(arg_name)
        return expanded
    
    def visit_Block(self, node) -> BlockList | None:
        if not node.body:
            return NoBlock(None)
        start_id = end_id = None
        event = None

        # Set a new record
        old_record = self.record
        self.record = Record(self.record)
        # If the parent function is not None, add the arguments to the record
        if self.parent_function is not None:
            function_node = self.parent_function
            function_id = generate_id((f'{PRO}name', self.record.resolve_function(function_node.name), function_node.name))
            # Expand struct params into individual field args
            expanded_args = self._expand_struct_params(function_node)
            arg_ids = [generate_id((f'{PRO}argument', function_id, arg_name)) for arg_name in expanded_args]
            for arg_name, arg_id in zip(expanded_args, arg_ids):
                self.record.declare_variable('argument', arg_name, arg_id)
            self.parent_function = None

        for statement in node.body:
            self.pending_blocks = []
            block = self.visit(statement)
            # Link any pending blocks (e.g., procedures_call for return-type functions)
            for pending_id in self.pending_blocks:
                if start_id is None:
                    start_id = pending_id
                if event is not None:
                    self.blocks[pending_id]['parent'] = end_id
                    event['next'] = pending_id
                end_id = pending_id
                event = self.blocks[end_id]
            self.pending_blocks = []
            if isinstance(block, BlockList) and not isinstance(block, NoBlock):
                # Simple understand: doubly linked lists
                statement_start, statement_end = block.get_start_end()
                if start_id is None:
                    start_id = statement_start
                if event is not None:
                    self.blocks[statement_start]['parent'] = end_id
                    event['next'] = statement_start
                end_id = statement_end
                event = self.blocks[end_id]
            elif not isinstance(block, NoBlock) and block is not None:
                raise_error(Error('Interpret', 'Invalid statement'))
        
        self.record = old_record

        if start_id is None:
            return NoBlock(None)
        return BlockList((start_id, end_id))

    def visit_Identifier(self, node) -> Variable | Block | String | Number | NoReturn:
        if not self.record.has_variable(node.name):
            if node.name in self.project['targets'][1]['variables']:
                return Variable(node.name, None)
            magic_number = {
                'e': math.e,
                'pi': math.pi,
            }
            special_values = {
                'nan': 'NaN',
                'inf': 'Infinity',
            }
            if node.name in special_values:
                return String(special_values[node.name])
            elif node.name in magic_number:
                return Number(magic_number[node.name])
            raise_error(Error('Interpret', f'Variable {node.name} not declared'))
        
        variable_record = self.record.resolve_variable(node.name)
        variable = variable_record.variables[node.name]
        if variable.type == 'variable':
            return Variable(node.name, variable_record)
        else:  # argument
            # In Scratch, it's a function call
            call_id = generate_id(('call', node))
            self.blocks[call_id] = {
                "opcode": "argument_reporter_string_number",
                "next": None,
                # Return the value only, and let external code to set the parent
                "parent": None,
                "inputs": {},
                # more=arg_id, because it's only an argument, and not a variable
                "fields": { "VALUE": [variable.more, None] },
                "shadow": False,
                "topLevel": False
            }
            return Block(call_id)
    
    def visit_VariableDeclaration(self, node) -> None:
        self.record.declare_variable('variable', node.name, node.is_const)
        variable_id = generate_id(('variable', node.name, self.record))
        if node.is_array:
            self.lists[variable_id] = [variable_id, []]
        else:
            self.variables[variable_id] = [variable_id, '[NOT ASSIGNED]']
    
    def visit_String(self, node) -> String:
        return String(node.value)

    def visit_Program(self, node) -> Block:
        event_id = generate_id(('event', node))
        event = self.blocks[event_id] = {
            'opcode': 'event_whenflagclicked',
            'next': None,
            'parent': None,
            'inputs': {},
            'fields': {},
            'shadow': False,
            'topLevel': True,
            'x': self.block_x,
            'y': 0,
        }
        self.block_x += TOP_LEVEL_GAP
        for statement in node.body:
            self.pending_blocks = []
            block = self.visit(statement)
            for pending_id in self.pending_blocks:
                self.blocks[pending_id]['parent'] = event_id
                event['next'] = pending_id
                event_id = pending_id
                event = self.blocks[event_id]
            self.pending_blocks = []
            if isinstance(block, BlockList) and not isinstance(block, NoBlock):
                # Simple understand: doubly linked lists
                statement_start, statement_end = block.get_start_end()
                self.blocks[statement_start]['parent'] = event_id
                event['next'] = statement_start
                event_id = statement_end
                event = self.blocks[event_id]
            elif not isinstance(block, NoBlock) and block is not None:
                raise_error(Error('Interpret', 'Invalid statement'))
        return Block(event_id)

    def visit_Number(self, node) -> Number:
        return Number(node.value)

    def visit_FunctionCall(self, node) -> Block | Variable:
        if not node.always_builtin \
               and self.record.has_function(node.name):
            return self._visit_custom_FunctionCall(node)
        return self._visit_builtin_FunctionCall(node)

    def _visit_custom_FunctionCall(self, node) -> Block | Variable:
        # Custom functions
        call_id = generate_id(('call', node))
        function_node = self.record.resolve_function(node.name).functions[node.name]
        function_id = generate_id((f'{PRO}name', self.record.resolve_function(function_node.name), function_node.name))
        # Expand struct params to get the actual Scratch arg names
        expanded_args = self._expand_struct_params(function_node)
        arg_ids = [generate_id((f'{PRO}argument', function_id, arg_name)) for arg_name in expanded_args]

        # mutation
        mutation = {
            'tagName': 'mutation',
            'children': [],
            'proccode': f'{function_id}{" %s" * len(expanded_args)}',
            'argumentids': json_with_settings(json.dumps, arg_ids),
            'warp': 'false'
        }

        # Expand call args: struct instance args get expanded to individual field args
        expanded_call_args: list = []
        for i, arg in enumerate(node.args):
            if i < len(function_node.args):
                param_name = function_node.args[i]
                if param_name in function_node.param_types:
                    # This param is a struct type, expand the arg to individual fields
                    struct_name = function_node.param_types[param_name]
                    if struct_name not in self.struct_defs:
                        raise_error(Error('Interpret', f'Struct "{struct_name}" not declared'))
                    struct_def = self.struct_defs[struct_name]
                    if isinstance(arg, Identifier) and not isinstance(arg, ListIdentifier):
                        instance_name = arg.name
                        for field in struct_def.instance_fields:
                            expanded_call_args.append(Identifier(f'{instance_name}.{field.name}'))
                    else:
                        raise_error(Error('Interpret', f'Expected a struct instance for parameter "{param_name}"'))
                else:
                    expanded_call_args.append(arg)
            else:
                expanded_call_args.append(arg)

        if len(expanded_call_args) < len(expanded_args):
            raise_error(Error('Interpret', f'Too few arguments in function {function_node.name}'))

        inputs = {}
        for i in range(len(expanded_call_args)):
            arg = self.visit(expanded_call_args[i])
            if i < len(expanded_args):
                # See _visit_builtin_FunctionCall function
                if isinstance(arg, Block):
                    self.blocks[arg.get_start_end()[0]]['parent'] = call_id
                arg_name = arg_ids[i]
                arg_value = arg.get_as_normal()
                inputs[arg_name] = arg_value
            else:
                raise_error(Error('Interpret', f'Too many arguments in function {node.name}'))
        self.blocks[call_id] = {
            "opcode": "procedures_call",
            "next": None,
            "parent": None,
            "inputs": inputs,
            "fields": {},
            "shadow": False,
            "topLevel": False,
            "mutation": mutation
        }

        # If the function has a return type, emit the call as a pending block
        # and return the variable reference for the caller
        if function_node.return_type is not None:
            self.pending_blocks.append(call_id)
            return_var_name = f'return_{function_node.name}'
            return Variable(return_var_name, None)

        return Block(call_id)

    def _visit_builtin_FunctionCall(self, node) -> Block:
        # Built-in functions
        call_id = generate_id(('call', node))
        if node.name not in BLOCK_TYPES:
            # If the function cannot be found in the built-in functions, raise an error
            raise_error(Error('Interpret', f'Function {node.name} not declared'))
        bt = BLOCK_TYPES[node.name]  # block type
        # Parse the arguments and remove any NoBlock(s)
        args = [self.visit(arg) for arg in node.args]
        args = [arg for arg in args if not isinstance(arg, NoBlock) and arg is not None]
        if len(args) < bt.required_arguments_count:
            raise_error(Error('Interpret', f'Too few arguments in function {node.name}'))
        fields, inputs = {}, {}
        for i, arg in enumerate(args):
            if i < len(bt.fields):
                if isinstance(arg, Variable) and arg.value[1] is not None:
                    # Then, by default assume that they are setting the variables
                    # TODO: modify the behavior
                    variable = arg.value[1].variables[arg.value[0]]
                    if variable.type == 'argument':
                        raise_error(Error('Interpret', 'Cannot set an argument variable'))
                    # more=is_const in there, because it's only a variable, and not an argument
                    if variable.more:
                        variable.change_counts += 1
                        # First change: init constant value
                        # Second change: raise an error
                        if variable.change_counts >= 2:
                            raise_error(Error('Interpret', 'Cannot set a constant variable'))
                value = arg.get_as_field()
                fields[bt.fields[i].name] = value
            elif i < len(bt.fields + bt.inputs):
                # Set a block parent
                if isinstance(arg, Block):
                    self.blocks[arg.get_start_end()[0]]['parent'] = call_id

                arg_type = bt.inputs[i - len(bt.fields)]
                if arg_type.type == 'shadow':
                    arg_value = arg.get_as_shadow()
                elif arg_type.type == 'block':
                    arg_value = arg.get_as_block()
                elif arg_type.type == 'normal':
                    arg_value = arg.get_as_normal()
                elif arg_type.type == 'boolean':
                    arg_value = arg.get_as_boolean()
                else:
                    raise ValueError(f'Invalid argument type {arg_type.type}')
                inputs[arg_type.name] = arg_value
            else:
                raise_error(Error('Interpret', f'Too many arguments in function {node.name}'))
        for extension in bt.extensions:
            if extension not in self.extensions:
                self.extensions.append(extension)
        self.blocks[call_id] = {
            'opcode': node.name,
            'next': None,
            'parent': None,
            'inputs': inputs,
            'fields': fields,
            'shadow': bt.shadow,
            'topLevel': False
        }
        return Block(call_id)
    
    def visit_FunctionDeclaration(self, node) -> None:
        # Expand struct params into individual field args
        expanded_args = self._expand_struct_params(node)

        # Create return variable if function has a return type
        return_var_id: str | None = None
        if node.return_type is not None:
            return_var_id = generate_id(('variable', f'return_{node.name}', None))
            self.variables[return_var_id] = [return_var_id, '[NOT ASSIGNED]']

        # ids
        definition_id = generate_id((f'{PRO}definition', node))
        prototype_id = generate_id((f'{PRO}prototype', node))
        self.record.declare_function(node)
        function_id = generate_id((f'{PRO}name', self.record, node.name))
        arg_ids = [generate_id((f'{PRO}argument', function_id, arg_name)) for arg_name in expanded_args]
        attributes = node.attributes

        # mutation
        mutation = {
            'tagName': 'mutation',
            'children': [],
            'proccode': f'{function_id}{" %s" * len(expanded_args)}',
            'argumentids': json_with_settings(json.dumps, arg_ids),
            'argumentnames':  json_with_settings(json.dumps, arg_ids),
            'argumentdefaults': json_with_settings(json.dumps, ['' * len(expanded_args)]),
            'warp': json_with_settings(json.dumps, 'norefresh' in attributes),
        }

        # inputs
        inputs = {}
        for arg_id in arg_ids:
            self.blocks[arg_id] = {
                "opcode": "argument_reporter_string_number",
                "next": None,
                "parent": prototype_id,
                "inputs": {},
                "fields": { "VALUE": [arg_id, None] },
                "shadow": True,
                "topLevel": False
            }
            inputs[arg_id] = [1, arg_id]

        # go to inner
        self.parent_function = node
        self.current_function_return_var = return_var_id
        inner_id = self.visit(node.body).get_start_end()[0]
        if inner_id is not None:
            self.blocks[inner_id]['parent'] = definition_id

        # blocks
        self.blocks[definition_id] = {
            'opcode': 'procedures_definition',
            'next': inner_id,
            'parent': None,
            'inputs': { 'custom_block': [1, prototype_id] },
            'fields': {},
            'shadow': False,
            'topLevel': True,
            'x': self.block_x,
            'y': 0,
        }
        self.block_x += TOP_LEVEL_GAP
        self.blocks[prototype_id] = {
            'opcode': 'procedures_prototype',
            "next": None,
            "parent": definition_id,
            "inputs": inputs,
            "fields": {},
            "shadow": True,
            "topLevel": False,
            "mutation": mutation
        }

    def visit_Custom(self, node) -> Custom:
        return Custom(node.name)
    
    def visit_Clone(self, node) -> BlockList | None:
        event_id = generate_id(('event', node))
        event = self.blocks[event_id] = {
            'opcode': 'control_start_as_clone',
            'next': None,
            'parent': None,
            'inputs': {},
            'fields': {},
            'shadow': False,
            'topLevel': True,
            'x': self.block_x,
            'y': 0,
        }
        self.block_x += TOP_LEVEL_GAP
        block = self.visit(node._clone_comparison)
        # Simple understand: doubly linked lists
        statement_start = block.get_start_end()[0]
        self.blocks[statement_start]['parent'] = event_id
        event['next'] = statement_start
        return self.visit_Block(node._parent)

    def visit_ListIdentifier(self, node) -> ListIdentifier:
        return ListIdentifier(node.name, self.record.resolve_variable(node.name))

    def visit_StructDefinition(self, node) -> None:
        """Store struct definition for later use in function params"""
        self.struct_defs[node.name] = node

    def visit_MemberAccess(self, node) -> Variable | Block | String | Number:
        """Visit member access like a.x"""
        # Get the field variable name: object_name.member_name
        field_var_name = f'{node.object_name}.{node.member_name}'
        
        # Check if this is a static field access (e.g., Point.origin)
        # Static fields are stored directly in the record
        static_field_record = self.record.resolve_variable(field_var_name) if self.record.has_variable(field_var_name) else None
        
        if static_field_record is not None:
            variable = static_field_record.variables.get(field_var_name)
            if variable is not None and variable.type == 'variable':
                return Variable(field_var_name, static_field_record)
        
        # Otherwise, treat it as a regular variable access
        if self.record.has_variable(field_var_name):
            variable_record = self.record.resolve_variable(field_var_name)
            variable = variable_record.variables[field_var_name]
            if variable.type == 'variable':
                return Variable(field_var_name, variable_record)
            else:  # argument
                call_id = generate_id(('call', node))
                self.blocks[call_id] = {
                    "opcode": "argument_reporter_string_number",
                    "next": None,
                    "parent": None,
                    "inputs": {},
                    "fields": { "VALUE": [variable.more, None] },
                    "shadow": False,
                    "topLevel": False
                }
        return Block(call_id)

    def visit_Return(self, node) -> BlockList:
        """Visit return statement: set return variable and stop script"""
        blocks: list = []

        # If there's a return value, set the return variable
        if node.value is not None:
            if self.current_function_return_var is None:
                raise_error(Error('Interpret', 'Cannot return a value from a void function'))
            value = self.visit(node.value)
            set_id = generate_id(('call', node))
            if isinstance(value, Block):
                self.blocks[value.get_start_end()[0]]['parent'] = set_id
            self.blocks[set_id] = {
                'opcode': 'data_setvariableto',
                'next': None,
                'parent': None,
                'inputs': {'VALUE': value.get_as_normal()},
                'fields': {'VARIABLE': [self.current_function_return_var, self.current_function_return_var]},
                'shadow': False,
                'topLevel': False,
            }
            blocks.append(set_id)

        # Create control_stop block to stop this script
        stop_id = generate_id(('call', node, 'stop'))
        self.blocks[stop_id] = {
            'opcode': 'control_stop',
            'next': None,
            'parent': None,
            'inputs': {},
            'fields': {'STOP_OPTION': ['this script', None]},
            'shadow': False,
            'topLevel': False,
        }
        blocks.append(stop_id)

        # Link blocks together
        for i in range(len(blocks) - 1):
            self.blocks[blocks[i]]['next'] = blocks[i + 1]
            self.blocks[blocks[i + 1]]['parent'] = blocks[i]

        if not blocks:
            return NoBlock(None)
        return BlockList((blocks[0], blocks[-1]))

    def visit_MemberAssignment(self, node) -> Block:
        """Visit member assignment like a.x = 2"""
        # Get the field variable name: object_name.member_name
        field_var_name = f'{node.object_name}.{node.member_name}'
        
        # Visit the value expression
        value = self.visit(node.value)
        
        # Check if the field variable exists
        if not self.record.has_variable(field_var_name):
            raise_error(Error('Interpret', f'Field "{node.member_name}" not declared in struct'))
        
        variable_record = self.record.resolve_variable(field_var_name)
        variable = Variable(field_var_name, variable_record)
        
        # Create the set variable block
        call_id = generate_id(('call', node))
        
        # Handle different value types
        if isinstance(value, Block):
            self.blocks[value.get_start_end()[0]]['parent'] = call_id
            value_arg = value.get_as_normal()
        elif isinstance(value, (String, Number)):
            value_arg = value.get_as_normal()
        elif isinstance(value, Variable):
            value_arg = value.get_as_normal()
        else:
            raise_error(Error('Interpret', 'Invalid value type for member assignment'))
        
        self.blocks[call_id] = {
            'opcode': 'data_setvariableto',
            'next': None,
            'parent': None,
            'inputs': {
                'VALUE': value_arg
            },
            'fields': {
                'VARIABLE': variable.get_as_field()
            },
            'shadow': False,
            'topLevel': False
        }
        
        # Check for const field
        variable_info = variable_record.variables.get(field_var_name)
        if variable_info is not None and variable_info.type == 'variable' and variable_info.more:
            # more is True for const fields
            variable_info.change_counts += 1
            if variable_info.change_counts >= 2:
                raise_error(Error('Interpret', 'Cannot modify a const field'))
        
        return Block(call_id)
