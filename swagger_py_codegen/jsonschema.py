from __future__ import absolute_import

import copy

import six
from collections import OrderedDict
from inspect import getsource

from .base import Code, CodeGenerator
from .parser import RefNode


class Schema(Code):
    template = 'jsonschema/schemas.tpl'
    dest_template = '%(package)s/%(module)s/schemas.py'
    override = True


def _parameters_to_schemas(params):
    locations = ['body', 'header', 'formData', 'query']
    for location in locations:
        required = []
        properties = {}
        for param in params:
            if param.get('in') != location:
                continue
            if location == 'body':
                # schema is required `in` is `body`
                yield location, param['schema']
                continue
            # prop = param.copy()
            # If the parameter is referanced more than once,it would be format only once.
            prop = copy.deepcopy(param)
            prop.pop('in')
            if param.get('required'):
                required.append(param['name'])
                prop.pop('required')
            properties[prop['name']] = prop
            prop.pop('name')
        if len(properties) == 0:
            continue
        yield location, dict(required=required, properties=properties)


def build_data(swagger):
    validators = OrderedDict()  # (endpoint, method) = {'body': schema_name or schema, 'query': schema_name, ..}
    filters = OrderedDict()  # (endpoint, method) = {'200': {'schema':, 'headers':, 'examples':}, 'default': ..}
    scopes = OrderedDict()  # (endpoint, method) = [scope_a, scope_b]

    # path parameters
    for path, _ in swagger.search(['paths', '*']):
        path_param = []
        try:
            path_param = swagger.get(path + ('parameters',))
        except KeyError:
            pass

        # methods
        for p, data in swagger.search(path + ('*',)):

            if p[-1] not in ['get', 'post', 'put', 'delete', 'patch', 'options', 'head']:
                continue
            method_param = []

            try:
                method_param = swagger.get(p + ('parameters',))
            except KeyError:
                pass

            endpoint = p[1]  # p: ('paths', '/some/path', 'method')
            method = p[-1].upper()
            # parameters as schema
            validator = dict(_parameters_to_schemas(path_param + method_param))
            #print 'parameters:::::::::::::', path_param, endpoint, method, validator, method_param
            if validator:
                validators[(endpoint, method)] = validator

            # responses
            responses = data.get('responses')
            if responses:
                filter = {}
                for status, res_data in six.iteritems(responses):
                    if isinstance(status, int) or status.isdigit():
                        filter[int(status)] = dict(
                            headers=res_data.get('headers'),
                            schema=res_data.get('schema')
                        )
                filters[(endpoint, method)] = filter

            # scopes
            for security in data.get('security', []):
                scopes[(endpoint, method)] = list(security.values()).pop()
                break
    data = dict(
        definitions={'definitions': swagger.origin_data.get('definitions', {}),
                     'parameters': swagger.origin_data.get('parameters', {})},
        validators=validators,
        filters=filters,
        scopes=scopes,
        base_path=swagger.base_path,
        merge_default=getsource(merge_default),
        normalize=getsource(normalize)
    )
    return data


class SchemaGenerator(CodeGenerator):

    def _process(self):
        yield Schema(build_data(self.swagger))


def merge_default(schema, value, get_first=True, resolver=None):
    # TODO: more types support
    type_defaults = {
        'integer': 9573,
        'string': 'something',
        'object': {},
        'array': [],
        'boolean': False
    }

    results = normalize(schema, value, type_defaults, resolver=resolver)
    if get_first:
        return results[0]
    return results


def build_default(schema, resolver=None):
    return merge_default(schema, None, resolver=resolver)


def normalize(schema, data, required_defaults=None, resolver=None):
    """Normalize data according to schema, applying defaults for missing required fields."""
    if required_defaults is None:
        required_defaults = {}

    if schema is None:
        return [data]

    # Resolve $ref if resolver is provided
    if resolver and '$ref' in schema:
        ref = schema['$ref']
        # Simple ref resolution - in practice might need more sophisticated handling
        try:
            resolved = resolver(ref)
            if resolved:
                schema = resolved
        except Exception:
            pass

    schema_type = schema.get('type')
    is_required = schema.get('required', False)

    # Handle when data is None
    if data is None:
        # For required fields, apply defaults
        if is_required:
            if schema_type in required_defaults:
                return [required_defaults[schema_type]]
            # For objects, build default from properties
            if schema_type == 'object':
                properties = schema.get('properties', {})
                default_obj = {}
                for prop_name, prop_schema in properties.items():
                    prop_required = prop_name in schema.get('required', [])
                    prop_defaults = normalize(prop_schema, None, required_defaults, resolver)
                    if prop_required and prop_defaults:
                        default_obj[prop_name] = prop_defaults[0]
                return [default_obj]
            # For arrays, return empty array
            if schema_type == 'array':
                return [[]]
        return [None]

    # Handle object type
    if schema_type == 'object':
        properties = schema.get('properties', {})
        result = {}
        for prop_name, prop_schema in properties.items():
            prop_required = prop_name in schema.get('required', [])
            prop_data = data.get(prop_name) if isinstance(data, dict) else None
            prop_defaults = normalize(prop_schema, prop_data, required_defaults, resolver)
            if prop_defaults:
                result[prop_name] = prop_defaults[0]
            elif prop_required and prop_defaults == [None]:
                # Required but got None back, try to get default
                default_val = normalize(prop_schema, None, required_defaults, resolver)
                result[prop_name] = default_val[0] if default_val else None
        return [result]

    # Handle array type
    if schema_type == 'array':
        items_schema = schema.get('items', {})
        result = []
        if isinstance(data, list):
            for item in data:
                item_defaults = normalize(items_schema, item, required_defaults, resolver)
                if item_defaults:
                    result.append(item_defaults[0])
        return [result]

    # For primitive types, return data as-is
    return [data]
