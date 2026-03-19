from __future__ import absolute_import
import os

from jinja2 import Environment, FileSystemLoader


class Code(object):

    template = 'code.tpl'
    dest_template = '%(package)s/%(basePath)s'
    override = False

    def __init__(self, data=None, dist_template=None, dist_env=None):
        self.data = data or {}
        self.dest_template = dist_template or self.dest_template
        self.dist_env = dist_env or {}

    def dest(self, env=None):
        env = env or {}
        env.update(self.dist_env)
        return self.dest_template % env

    def before_render(self, jinja_env):
        pass


class CodeGenerator(object):
    dependencies = []

    def __init__(self, swagger):
        self.swagger = swagger
        self._codes = []
        self._processed = False

    def _dependence_callback(self, code):
        """Process a dependency code object"""
        if code:
            code.generate()

    def _process(self):
        """Process swagger data to generate code objects"""
        self._processed = True

    def generate(self):
        """Generate code for all dependencies and processed objects"""
        # Process dependencies first
        for dependency in self.dependencies:
            if isinstance(dependency, CodeGenerator):
                dependency.generate()
            elif hasattr(dependency, 'generate'):
                self._dependence_callback(dependency)
        
        # Process current generator
        self._process()
        
        # Generate all code objects
        for code in self._codes:
            if hasattr(code, 'generate'):
                code.generate()


class Template(object):

    def __init__(self):
        self.loader = FileSystemLoader(os.path.join(
            os.path.dirname(__file__), 'templates'))
        self.env = Environment(loader=self.loader)

    def add_searchpath(self, path):
        self.loader.searchpath.insert(0, path)

    def render(self, template_name, **kwargs):
        template = self.env.get_template(template_name)
        return template.render(**kwargs)

    def render_code(self, code):
        code.before_render(self)
        return self.render(code.template, **code.data)
