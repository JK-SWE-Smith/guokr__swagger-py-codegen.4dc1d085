from __future__ import absolute_import, print_function
import re
from collections import OrderedDict

from .base import Code, CodeGenerator
from .jsonschema import Schema, SchemaGenerator, build_default
import six

SUPPORT_METHODS = ['get', 'post', 'put', 'delete', 'patch', 'options', 'head']


class Router(Code):

    template = 'falcon/routers.tpl'
    dest_template = '%(package)s/%(module)s/routes.py'
    override = True


class View(Code):

    template = 'falcon/view.tpl'
    dest_template = '%(package)s/%(module)s/api/%(view)s.py'
    override = False


class Specification(Code):

    template = 'falcon/specification.tpl'
    dest_template = '%(package)s/static/%(module)s/swagger.json'
    override = True


class Validator(Code):

    template = 'falcon/validators.tpl'
    dest_template = '%(package)s/%(module)s/validators.py'
    override = True


class Api(Code):

    template = 'falcon/api.tpl'
    dest_template = '%(package)s/%(module)s/api/__init__.py'


class Blueprint(Code):

    template = 'falcon/blueprint.tpl'
    dest_template = '%(package)s/%(module)s/__init__.py'


class App(Code):

    template = 'falcon/app.tpl'
    dest_template = '%(package)s/__init__.py'


class Requirements(Code):

    template = 'falcon/requirements.tpl'
    dest_template = 'requirements.txt'


class UIIndex(Code):

    template = 'ui/index.html'
    dest_template = '%(package)s/static/swagger-ui/index.html'


def _swagger_to_falcon_url(url, swagger_path_node):
    types = {
        'integer': 'int',
        'long': 'int',
        'float': 'float',
        'double': 'float'
    }
    node = swagger_path_node
    params = re.findall(r'\{([^\}]+?)\}', url)
    url = re.sub(r'{(.*?)}', '{\\1}', url)

    def _type(parameters):
        for p in parameters:
            if p.get('in') != 'path':
                continue
            t = p.get('type', 'string')
            if t in types:
                yield '{%s}' % p['name'], '{%s}' % p['name']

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
        'formData': 'form',
        'header': 'headers',
        'query': 'params'
    }
    return location_map.get(swagger_location)


class FalconGenerator(CodeGenerator):
    dependencies = [SchemaGenerator]

    def __init__(self, swagger):
        """Initialize the Falcon generator with swagger spec."""
        self.swagger = swagger
        self._data = {}
        self._codes = []
        
    def _dependence_callback(self, code):
        """Handle callback from dependency generators."""
        if isinstance(code, Schema):
            self._data['schema'] = code
            
    def _process_data(self):
        """Process swagger data into internal format."""
        self._data['info'] = self.swagger.get('info', {})
        self._data['host'] = self.swagger.get('host', '')
        self._data['base_path'] = self.swagger.get('base_path', '/')
        self._data['schemes'] = self.swagger.get('schemes', ['http'])
        self._data['paths'] = self.swagger.get('paths', {})
        self._data['definitions'] = self.swagger.get('definitions', {})
        self._data['security_definitions'] = self.swagger.get('securityDefinitions', {})
        
        # Process paths to extract endpoints
        endpoints = []
        for path, methods in self._data['paths'].items():
            url, params = _swagger_to_falcon_url(path, methods)
            endpoint = {
                'path': path,
                'url': url,
                'params': params,
                'resource_name': _path_to_resource_name(path),
                'endpoint_name': _path_to_endpoint(path),
            }
            
            for method in SUPPORT_METHODS:
                if method in methods:
                    operation = methods[method]
                    endpoint[method] = {
                        'summary': operation.get('summary', ''),
                        'description': operation.get('description', ''),
                        'operation_id': operation.get('operationId', ''),
                        'responses': operation.get('responses', {}),
                        'parameters': operation.get('parameters', []),
                        'tags': operation.get('tags', []),
                    }
            endpoints.append(endpoint)
        
        self._data['endpoints'] = endpoints
        self._data['oauth_scopes'] = self._get_oauth_scopes()
        
    def _get_oauth_scopes(self):
        """Extract OAuth scopes from swagger spec."""
        scopes = {}
        security_defs = self._data.get('security_definitions', {})
        for name, definition in security_defs.items():
            if definition.get('type') == 'oauth2':
                scopes[name] = definition.get('scopes', {})
        return scopes
        
    def _process(self):
        """Main processing method to generate code."""
        self._process_data()
        
        # Generate Router
        router = Router(self._data)
        self._codes.append(router)
        
        # Generate View for each endpoint
        for endpoint in self._data['endpoints']:
            view_data = dict(self._data)
            view_data.update(endpoint)
            view = View(view_data)
            self._codes.append(view)
        
        # Generate Specification (swagger.json)
        specification = Specification(self.swagger)
        self._codes.append(specification)
        
        # Generate Validator
        validator = Validator(self._data)
        self._codes.append(validator)
        
        # Generate API
        api = Api(self._data)
        self._codes.append(api)
        
        # Generate Blueprint
        blueprint = Blueprint(self._data)
        self._codes.append(blueprint)
        
        # Generate App
        app = App(self._data)
        self._codes.append(app)
        
        # Generate Requirements
        requirements = Requirements(self._data)
        self._codes.append(requirements)
        
        # Generate UI Index
        ui_index = UIIndex(self._data)
        self._codes.append(ui_index)
        
        return self._codes
