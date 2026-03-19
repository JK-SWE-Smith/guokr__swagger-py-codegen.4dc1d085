from __future__ import absolute_import
import re
from collections import OrderedDict

from .base import Code, CodeGenerator
from .jsonschema import build_default, build_data
import six

SUPPORT_METHODS = ['get', 'post', 'put', 'delete', 'patch', 'options', 'head']


class Schema(Code):

    template = 'sanic/schemas.tpl'
    dest_template = '%(package)s/%(module)s/schemas.py'
    override = True


class Router(Code):

    template = 'sanic/routers.tpl'
    dest_template = '%(package)s/%(module)s/routes.py'
    override = True


class View(Code):

    template = 'sanic/view.tpl'
    dest_template = '%(package)s/%(module)s/api/%(view)s.py'
    override = False


class Specification(Code):

    template = 'sanic/specification.tpl'
    dest_template = '%(package)s/static/%(module)s/swagger.json'
    override = True


class Validator(Code):

    template = 'sanic/validators.tpl'
    dest_template = '%(package)s/%(module)s/validators.py'
    override = True


class Api(Code):

    template = 'sanic/api.tpl'
    dest_template = '%(package)s/%(module)s/api/__init__.py'


class Blueprint(Code):

    template = 'sanic/blueprint.tpl'
    dest_template = '%(package)s/%(module)s/__init__.py'


class App(Code):

    template = 'sanic/app.tpl'
    dest_template = '%(package)s/__init__.py'


class Requirements(Code):

    template = 'sanic/requirements.tpl'
    dest_template = 'requirements.txt'


class UIIndex(Code):

    template = 'ui/index.html'
    dest_template = '%(package)s/static/swagger-ui/index.html'


class SchemaGenerator(CodeGenerator):

    def _process(self):
        yield Schema(build_data(self.swagger))


def _swagger_to_sanic_url(url, swagger_path_node):
    types = {
        'integer': 'int',
        'long': 'int',
        'float': 'float',
        'double': 'float'
    }
    node = swagger_path_node
    params = re.findall(r'\{([^\}]+?)\}', url)
    url = re.sub(r'{(.*?)}', '<\\1>', url)

    def _type(parameters):
        for p in parameters:
            if p.get('in') != 'path':
                continue
            t = p.get('type', 'string')
            if t in types:
                yield '<%s>' % p['name'], '<%s:%s>' % (types[t], p['name'])

    for old, new in _type(node.get('parameters', [])):
        url = url.replace(old, new)

    for k in SUPPORT_METHODS:
        if k in node:
            for old, new in _type(node[k].get('parameters', [])):
                url = url.replace(old, new)

    return url, params


if six.PY3:
    def _remove_characters(text, deletechars):
        return text.translate({ord(x): None for x in deletechars})
else:
    def _remove_characters(text, deletechars):
        return text.translate(None, deletechars)


def _path_to_endpoint(swagger_path):
    return _remove_characters(
        swagger_path.strip('/').replace('/', '_').replace('-', '_'),
        '{}')


def _path_to_resource_name(swagger_path):
    return _remove_characters(swagger_path.title(), '{}/_-')


def _location(swagger_location):
    location_map = {
        'body': 'json',
        'header': 'headers',
        'formData': 'form',
        'query': 'args'
    }
    return location_map.get(swagger_location)


class SanicGenerator(CodeGenerator):
    dependencies = [SchemaGenerator]

    def __init__(self, swagger):
        """Initialize the Sanic generator with a swagger spec."""
        super(SanicGenerator, self).__init__(swagger)
        self._schemas = None
        self._data = {}

    def _dependence_callback(self, code):
        """Handle the generated schema code from dependency."""
        self._schemas = code

    def _process_data(self):
        """Process the swagger data and extract relevant information."""
        self._data = build_default(self.swagger)
        
        # Extract paths and process them
        paths = self.swagger.get('paths', {})
        processed_paths = []
        
        for path, path_item in paths.items():
            url, params = _swagger_to_sanic_url(path, path_item)
            endpoint = _path_to_endpoint(path)
            resource_name = _path_to_resource_name(path)
            
            operations = []
            for method in SUPPORT_METHODS:
                if method in path_item:
                    operation = path_item[method]
                    operation_id = operation.get('operationId', '')
                    if not operation_id:
                        operation_id = '%s_%s' % (method, resource_name)
                    
                    # Get response schema
                    responses = operation.get('responses', {})
                    response_schema = None
                    if '200' in responses:
                        response_schema = responses['200'].get('schema')
                    
                    # Get parameters
                    parameters = operation.get('parameters', [])
                    processed_params = []
                    for param in parameters:
                        param_copy = dict(param)
                        param_copy['location'] = _location(param.get('in', ''))
                        processed_params.append(param_copy)
                    
                    operations.append({
                        'method': method.upper(),
                        'operation_id': operation_id,
                        'summary': operation.get('summary', ''),
                        'description': operation.get('description', ''),
                        'parameters': processed_params,
                        'response_schema': response_schema,
                        'responses': responses,
                        'tags': operation.get('tags', []),
                        'security': operation.get('security', []),
                    })
            
            if operations:
                processed_paths.append({
                    'path': path,
                    'url': url,
                    'endpoint': endpoint,
                    'resource_name': resource_name,
                    'operations': operations,
                    'parameters': params,
                })
        
        self._data['paths'] = processed_paths
        
        # Get definitions
        self._data['definitions'] = self.swagger.get('definitions', {})
        
        # Get security definitions
        self._data['security_definitions'] = self.swagger.get('securityDefinitions', {})
        
        # Get OAuth scopes
        self._data['oauth_scopes'] = self._get_oauth_scopes()

    def _get_oauth_scopes(self):
        """Extract OAuth scopes from the swagger spec."""
        scopes = {}
        security_definitions = self.swagger.get('securityDefinitions', {})
        
        for name, definition in security_definitions.items():
            if definition.get('type') == 'oauth2':
                flow = definition.get('flow', 'accessCode')
                if flow == 'accessCode' or flow == 'authorizationCode':
                    scopes.update(definition.get('scopes', {}))
                elif flow == 'implicit':
                    scopes.update(definition.get('scopes', {}))
                elif flow == 'application':
                    scopes.update(definition.get('scopes', {}))
                elif flow == 'password':
                    scopes.update(definition.get('scopes', {}))
        
        return scopes

    def _process(self):
        """Generate all the code files for the Sanic application."""
        self._process_data()
        
        # Build context for templates
        context = {
            'package': self.package,
            'module': self.module,
            'schemas': self._schemas,
            'data': self._data,
            'swagger': self.swagger,
        }
        
        # Generate Schema (already done by dependency)
        if self._schemas:
            yield self._schemas
        
        # Generate Router
        yield Router(context)
        
        # Generate Views
        paths = self._data.get('paths', [])
        endpoints = {}
        for path_data in paths:
            resource_name = path_data['resource_name']
            if resource_name not in endpoints:
                endpoints[resource_name] = path_data
        
        for resource_name, path_data in endpoints.items():
            view_context = dict(context)
            view_context['view'] = path_data
            yield View(view_context)
        
        # Generate Specification (swagger.json)
        yield Specification(context)
        
        # Generate Validators
        yield Validator(context)
        
        # Generate API
        yield Api(context)
        
        # Generate Blueprint
        yield Blueprint(context)
        
        # Generate App
        yield App(context)
        
        # Generate Requirements
        yield Requirements(context)
        
        # Generate UI Index
        yield UIIndex(context)
