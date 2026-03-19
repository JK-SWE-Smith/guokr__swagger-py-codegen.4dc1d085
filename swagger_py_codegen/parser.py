# -*- coding: utf-8 -*-
from __future__ import absolute_import

import copy
import six
from six.moves import map

import dpath.util
from jsonspec.reference import resolve


def schema_var_name(path):
    return ''.join(map(str.capitalize, map(str, path)))


class RefNode(object):

    def __init__(self, data, ref):
        self.ref = ref
        self._data = data

    def __getitem__(self, key):
        return self._data.__getitem__(key)

    def __setitem__(self, key, value):
        return self._data.__setitem__(key, value)

    def __getattr__(self, key):
        """TODO: Implement this function"""
        return self._data[key]

    def __iter__(self):
        return self._data.__iter__()

    def __repr__(self):
        return repr({'$ref': self.ref})

    def __eq__(self, other):
        if isinstance(other, RefNode):
            return self._data == other._data and self.ref == other.ref
        elif six.PY2:
            return object.__eq__(other)
        elif six.PY3:
            return object.__eq__(self, other)
        else:
            return False

    def __deepcopy__(self, memo):
        return RefNode(copy.deepcopy(self._data), self.ref)

    def copy(self):
        return RefNode(self._data, self.ref)


class Swagger(object):

    separator = '\0'

    def __init__(self, data):
        self.data = data
        self.origin_data = copy.deepcopy(data)
        self._definitions = []
        self._resolve_definitions()
        self._get_cached = {}

        self._process_ref()

    def _process_ref(self):
        """
        resolve all references util no reference exists
        """
        for path, ref in self.search(['**', '$ref']):
            data = resolve(self.data, ref)
            path = path[:-1]
            self.set(path, RefNode(data, ref))

    def _resolve_definitions(self):
        """
        ensure there not exists circular references and load definitions
        """
        # Get definitions from Swagger 2.0 or OpenAPI 3.x
        definitions = self.data.get('definitions', {})
    
        # For OpenAPI 3.x, definitions might be in components/schemas
        if not definitions:
            components = self.data.get('components', {})
            definitions = components.get('schemas', {})
    
        # If still not found, check for $defs (OpenAPI 3.1+)
        if not definitions:
            definitions = self.data.get('$defs', {})
    
        # Check for circular references
        for def_name, def_schema in definitions.items():
            self._check_circular(def_name, def_schema, set(), definitions)
    
        # Load definitions into _definitions list
        self._definitions = list(definitions.keys())

    def _check_circular(self, def_name, schema, visited, all_definitions):
        """
        Check for circular references in a definition schema
        """
        if def_name in visited:
            raise ValueError('Circular reference detected in definition: %s' % def_name)
    
        visited.add(def_name)
    
        if isinstance(schema, dict):
            # Check $ref
            ref = schema.get('$ref')
            if ref:
                # Extract the definition name from the reference
                # e.g., "#/definitions/Name" or "#/$defs/Name"
                ref_parts = ref.split('/')
                ref_name = ref_parts[-1]
                if ref_name in all_definitions:
                    self._check_circular(ref_name, all_definitions[ref_name], visited, all_definitions)
        
            # Recursively check nested schemas
            for value in schema.values():
                self._check_circular(def_name, value, visited, all_definitions)
    
        visited.remove(def_name)

    def search(self, path):
        for p, d in dpath.util.search(
                self.data, list(path), True, self.separator):
            yield tuple(p.split(self.separator)), d

    def get(self, path):
        key = ''.join(path)
        if key not in self._get_cached:
            value = self.data
            for p in path:
                value = value[p]
            self._get_cached[key] = value
        return self._get_cached[key]

    def set(self, path, data):
        _set(self.data, path, data)

    @property
    def definitions(self):
        return self._definitions

    @property
    def scopes_supported(self):
        for _, data in self.search(['securityDefinitions', '*', 'scopes']):
            return list(data.keys())
        return []

    @property
    def module_name(self):
        return self.base_path.strip('/').replace('/', '_')

    @property
    def base_path(self):
        return self.data.get('basePath', '/v1')


def _set(obj, path, value):
    """
    set value for path in the given obj only if path exists.
    if not, IndexError or KeyError will be raised.
    params:
        obj - dict or list object
        path - list object represents keys in object
        value - value to be set
    """
    target = obj
    for elem in path[:-1]:
        if isinstance(target, list):
            target = target[int(elem)]
        elif isinstance(target, dict):
            if elem not in target:
                # special handler out of int status_code
                # definition in swagger spec
                elem = int(elem)
            target = target[elem]
        else:
            raise TypeError('try to extract `%s` from target %s'
                            % (elem, target))
    idx = path[-1]
    if isinstance(target, dict):
        target[idx] = value
    elif isinstance(target, list):
        target[int(idx)] = value
    else:
        raise TypeError('try to set `%s` for target %s' % (idx, target))
