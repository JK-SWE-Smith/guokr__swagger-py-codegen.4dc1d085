from __future__ import absolute_import
import re
from collections import OrderedDict

from .base import Code, CodeGenerator
from .jsonschema import Schema, SchemaGenerator, build_default
import six

SUPPORT_METHODS = ['get', 'post', 'put', 'delete', 'patch', 'options', 'head']


class Router(Code):
    template = 'flask/routers.tpl'
    dest_template = '%(package)s/%(module)s/routes.py'
    override = True


class View(Code):
    template = 'flask/view.tpl'
    dest_template = '%(package)s/%(module)s/api/%(view)s.py'
    override = False


class Specification(Code):
    template = 'flask/specification.tpl'
    dest_template = '%(package)s/static/%(module)s/swagger.json'
    override = True


class Validator(Code):
    template = 'flask/validators.tpl'
    dest_template = '%(package)s/%(module)s/validators.py'
    override = True


class Api(Code):
    template = 'flask/api.tpl'
    dest_template = '%(package)s/%(module)s/api/__init__.py'


class Blueprint(Code):
    template = 'flask/blueprint.tpl'
    dest_template = '%(package)s/%(module)s/__init__.py'


class App(Code):
    template = 'flask/app.tpl'
    dest_template = '%(package)s/__init__.py'


class Requirements(Code):
    template = 'flask/requirements.tpl'
    dest_template = 'requirements.txt'


class UIIndex(Code):
    template = 'ui/index.html'
    dest_template = '%(package)s/static/swagger-ui/index.html'


def _swagger_to_flask_url(url, swagger_path_node):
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
                yield p['name'] % '<%s>', '<%s:%s>' % (types[t], p['name'])

    for method, param in six.iteritems(node):
        for old, new in _type(param.get('parameters', [])):
            url = url.replace(old, new)

        for k in SUPPORT_METHODS:
            if k in param:
                for old, new in _type(param[k].get('parameters', [])):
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


class FlaskGenerator(CodeGenerator):
    dependencies = [SchemaGenerator]

    def __init__(self, swagger):
        """TODO: Implement this function"""
        self.swagger = swagger
        self._codes = [
            Router,
            View,
            Specification,
            Validator,
            Api,
            Blueprint,
            App,
            Requirements,
            UIIndex,
        ]
        self._data = {}
        self._processed = False

    def _dependence_callback(self, code):
        """TODO: Implement this function"""
        if isinstance(code, Schema):
            self._data['schemas'] = code

    def _process_data(self):
        """TODO: Implement this function"""
        self._data['swagger'] = self.swagger
        self._data['endpoints'] = []
        self._data['views'] = OrderedDict()
        self._data['blueprint_name'] = self.swagger.get('basePath', 'api').strip('/')
        self._data['package'] = self.swagger.get('x-package', 'myapp')
        self._data['module'] = self.swagger.get('x-module', 'v1')
        self._data['spec_file'] = 'swagger.json'
        
        paths = self.swagger.get('paths', {})
        for path, methods in paths.items():
            endpoint = _path_to_endpoint(path)
            resource_name = _path_to_resource_name(path)
            url, params = _swagger_to_flask_url(path, methods)
            
            endpoint_data = {
                'path': path,
                'url': url,
                'endpoint': endpoint,
                'resource_name': resource_name,
                'params': params,
                'methods': []
            }
            
            for method in SUPPORT_METHODS:
                if method in methods:
                    method_data = methods[method]
                    operation_id = method_data.get('operationId', '{}_{}'.format(method, endpoint))
                    endpoint_data['methods'].append({
                        'method': method,
                        'operation_id': operation_id,
                        'summary': method_data.get('summary', ''),
                        'parameters': method_data.get('parameters', []),
                        'responses': method_data.get('responses', {}),
                    })
                    
                    if resource_name not in self._data['views']:
                        self._data['views'][resource_name] = {
                            'path': path,
                            'url': url,
                            'operations': []
                        }
                    
                    self._data['views'][resource_name]['operations'].append({
                        'method': method.upper(),
                        'operation_id': operation_id,
                        'summary': method_data.get('summary', ''),
                        'parameters': method_data.get('parameters', []),
                        'responses': method_data.get('responses', {}),
                    })
            
            if endpoint_data['methods']:
                self._data['endpoints'].append(endpoint_data)
        
        self._data['oauth_scopes'] = self._get_oauth_scopes()
        
        security = self.swagger.get('security', [])
        self._data['security'] = security

    def _get_oauth_scopes(self):
        """TODO: Implement this function"""
        scopes = []
        security_definitions = self.swagger.get('securityDefinitions', {})
        for sec_def in security_definitions.values():
            if sec_def.get('type') == 'oauth2':
                flows = sec_def.get('flows', {})
                for flow in flows.values():
                    flow_scopes = flow.get('scopes', {})
                    for scope_name, scope_desc in flow_scopes.items():
                        scopes.append({
                            'name': scope_name,
                            'description': scope_desc
                        })
        return scopes

    def _process(self):
        """TODO: Implement this function"""
        if not self._processed:
            self._process_data()
            self._processed = True
        
        for code_class in self._codes:
            code = code_class()
            code.generate(self._data)
