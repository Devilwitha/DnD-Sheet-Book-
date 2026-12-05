"""zeroconf 0.147.0 as pure Python for python-for-android v2024.01.21.

The bundled p4a recipe targets 0.24.5. Newer zeroconf releases try to build
optional Cython extensions in setup.py, which would compile for the build
machine instead of Android. SKIP_CYTHON keeps the package pure Python;
zeroconf supports that officially.
"""
from pythonforandroid.recipe import PythonRecipe


class ZeroconfRecipe(PythonRecipe):
    name = 'zeroconf'
    version = '0.147.0'
    url = 'https://pypi.python.org/packages/source/z/zeroconf/zeroconf-{version}.tar.gz'
    depends = ['setuptools', 'ifaddr']
    call_hostpython_via_targetpython = False

    def get_recipe_env(self, arch=None, with_flags_in_cc=True):
        env = super().get_recipe_env(arch, with_flags_in_cc)
        env['SKIP_CYTHON'] = '1'
        return env


recipe = ZeroconfRecipe()
