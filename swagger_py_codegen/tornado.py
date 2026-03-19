from __future__ import absolute_import
import re
from collections import OrderedDict

from .base import Code, CodeGenerator
from .jsonschema import Schema, SchemaGenerator, build_default
import six

SUPPORT_METHODS = ['get', 'post', 'put', 'delete', 'patch', 'options', 'head']


class Router(Code):

    template = 'tornado/routers.tpl'
    dest_template = '%(package)s/%(module)s/routes.py'
    override = True


class View(Code):

    template = 'tornado/view.tpl'
    dest_template = '%(package)s/%(module)s/api/%(view)s.py'
    override = False


class Specification(Code):

    template = 'tornado/specification.tpl'
    dest_template = '%(package)s/static/%(module)s/swagger.json'
    override = True


class Validator(Code):

    template = 'tornado/validators.tpl'
    dest_template = '%(package)s/%(module)s/validators.py'
    override = True


class Api(Code):

    template = 'tornado/api.tpl'
    dest_template = '%(package)s/%(module)s/api/__init__.py'


class Blueprint(Code):

    template = 'tornado/blueprint.tpl'
    dest_template = '%(package)s/%(module)s/__init__.py'


class App(Code):

    template = 'tornado/app.tpl'
    dest_template = '%(package)s/__init__.py'


class Requirements(Code):

    template = 'tornado/requirements.tpl'
    dest_template = 'requirements.txt'


class Core(Code):

    template = 'tornado/core.tpl'
    dest_template = '%(package)s/core/__init__.py'


class UIIndex(Code):

    template = 'ui/index.html'
    dest_template = '%(package)s/static/swagger-ui/index.html'


def _swagger_to_tornado_url(url, swagger_path_node):
    node = swagger_path_node
    params = re.findall(r'\{([^\}]+?)\}', url)
    url = re.sub(r'{(.*?)}', '<<\\1>>', url)

    def _type(parameters):
        for p in parameters:
            if p.get('in') != 'path':
                continue

            yield '<<%s>>' % p['name'], '(?P<%s>[^/]+?)' % p['name']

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


class TornadoGenerator(CodeGenerator):
    dependencies = [SchemaGenerator]

    def __init__(self, swagger):
        """Initialize the TornadoGenerator with a swagger spec."""
        self.swagger = swagger
        self._data = {}
        super(TornadoGenerator, self).__init__(swagger)

    def _dependence_callback(self, code):
        """Handle dependency callback from SchemaGenerator."""
        if isinstance(code, Schema):
            self._data['definitions'] = code

    def _process_data(self):
        """Process the swagger data to extract necessary information."""
        info = self.swagger.get('info', {})
        title = info.get('title', 'api')
        
        # Package name from title
        package = _remove_characters(title.lower(), ' ')
        module = package
        
        self._data['package'] = package
        self._data['module'] = module
        self._data['title'] = title
        self._data['version'] = info.get('version', '1.0.0')
        
        # Process paths
        paths = self.swagger.get('paths', {})
        processed_paths = []
        
        for path, path_item in paths.items():
            url, params = _swagger_to_tornado_url(path, path_item)
            endpoint = _path_to_endpoint(path)
            resource_name = _path_to_resource_name(path)
            
            path_data = {
                'path': path,
                'url': url,
                'params': params,
                'endpoint': endpoint,
                'resource_name': resource_name,
                'operations': []
            }
            
            for method in SUPPORT_METHODS:
                if method in path_item:
                    operation = path_item[method]
                    operation_id = operation.get('operationId', endpoint + '_' + method)
                    
                    op_data = {
                        'method': method,
                        'operation_id': operation_id,
                        'summary': operation.get('summary'),
                        'description': operation.get('description'),
                        'tags': operation.get('tags', []),
                        'parameters': operation.get('parameters', []),
                        'responses': operation.get('responses', {}),
                        'security': operation.get('security', []),
                    }
                    
                    # Process parameters
                    for param in op_data['parameters']:
                        param['location'] = _location(param.get('in', 'query'))
                    
                    path_data['operations'].append(op_data)
            
            if path_data['operations']:
                processed_paths.append(path_data)
        
        self._data['paths'] = processed_paths
        
        # Get definitions
        self._data['definitions'] = self.swagger.get('definitions', {})
        
        # Get host and base path
        self._data['host'] = self.swagger.get('host', '')
        self._data['base_path'] = self.swagger.get('base_path', '/')
        self._data['schemes'] = self.swagger.get('schemes', ['http'])
        
        # Get security definitions
        self._data['security_definitions'] = self.swagger.get('securityDefinitions', {})
        
        # Get OAuth scopes
        self._data['oauth_scopes'] = self._get_oauth_scopes()

    def _get_oauth_scopes(self):
        """Get OAuth scopes from security definitions."""
        scopes = []
        security_definitions = self.swagger.get('securityDefinitions', {})
        
        for sec_name, sec_def in security_definitions.items():
            if sec_def.get('type') == 'oauth2':
                scp = sec_def.get('scopes', {})
                for scope_name, scope_desc in scp.items():
                    scopes.append({
                        'scope': scope_name,
                        'description': scope_desc,
                        'security': sec_name
                    })
        
        return scopes

    def _process(self):
        """Process and generate all Tornado code files."""
        self._process_data()
        
        # Generate Router
        router = Router(self._data)
        self._codes.append(router)
        
        # Generate Views for each path
        for path_data in self._data['paths']:
            for operation in path_data['operations']:
                view_data = {
                    'package': self._data['package'],
                    'module': self._data['module'],
                    'path': path_data['path'],
                    'url': path_data['url'],
                    'endpoint': path_data['endpoint'],
                    'resource_name': path_data['resource_name'],
                    'method': operation['method'],
                    'operation_id': operation['operation_id'],
                    'summary': operation['summary'],
                    'description': operation['description'],
                    'tags': operation['tags'],
                    'parameters': operation['parameters'],
                    'responses': operation['responses'],
                    'security': operation['security'],
                    'definitions': self._data['definitions'],
                    'oauth_scopes': self._data.get('oauth_scopes', []),
                }
                view = View(view_data)
                self._codes.append(view)
        
        # Generate Specification (swagger.json)
        spec_data = {
            'package': self._data['package'],
            'module': self._data['module'],
            'swagger': self.swagger
        }
        specification = Specification(spec_data)
        self._codes.append(specification)
        
        # Generate Validator
        validator_data = {
            'package': self._data['package'],
            'module': self._data['module'],
            'definitions': self._data['definitions'],
        }
        validator = Validator(validator_data)
        self._codes.append(validator)
        
        # Generate Api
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
        
        # Generate Core
        core = Core(self._data)
        self._codes.append(core)
        
        # Generate UIIndex
        ui_data = {
            'package': self._data['package'],
            'module': self._data['module'],
        }
        ui_index = UIIndex(ui_data)
        self._codes.append(ui_index)
