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
        return self._data.__getattribute__(key)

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
    separator = '\x00'

    def __init__(self, data):
        self._data = data
        self._process_ref()
        self._resolve_definitions()

    def _process_ref(self):
        """
        resolve all references util no reference exists
        """
        changed = True
        while changed:
            changed = False
            for path, value in dpath.util.search(self._data, '**/$ref').items():
                ref_path = self.separator.join(path)
                ref_value = dpath.util.get(self._data, ref_path)
                if isinstance(ref_value, dict) and '$ref' in ref_value:
                    ref = ref_value['$ref']
                    if ref.startswith('#/'):
                        # Internal reference
                        parts = ref[2:].split('/')
                        target = self._data
                        for part in parts:
                            if part in target:
                                target = target[part]
                            else:
                                break
                        else:
                            # Successfully resolved
                            dpath.util.set(self._data, ref_path, target)
                            changed = True

    def _resolve_definitions(self):
        """
        ensure there not exists circular references and load definitions
        """
        # Definitions are already loaded as part of the data
        # This method can be used for additional validation if needed
        pass

    def search(self, path):
        """Search for path in the swagger data"""
        return dpath.util.search(self._data, path)

    def get(self, path):
        """Get value at path"""
        return dpath.util.get(self._data, path)

    def set(self, path, data):
        """Set value at path"""
        dpath.util.set(self._data, path, data)

    @property
    def definitions(self):
        """Return definitions from swagger"""
        return self._data.get('definitions', {})

    @property
    def scopes_supported(self):
        """Return scopes supported"""
        return self._data.get('scopes', {})

    @property
    def module_name(self):
        """Return module name from info"""
        info = self._data.get('info', {})
        return info.get('title', '')

    @property
    def base_path(self):
        """Return base path"""
        return self._data.get('basePath', '')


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
