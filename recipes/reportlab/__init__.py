"""Package ReportLab 4 without the optional native rendering accelerators."""
from pythonforandroid.recipe import PythonRecipe


class ReportLabRecipe(PythonRecipe):
    version = '4.4.10'
    url = 'https://files.pythonhosted.org/packages/source/r/reportlab/reportlab-{version}.tar.gz'
    depends = ['setuptools', 'Pillow', 'charset-normalizer']
    site_packages_name = 'reportlab'
    # Use the hostpython build directly: only then the setuptools installed by
    # the setuptools recipe is on PYTHONPATH (otherwise setup.py fails with
    # "No module named 'setuptools'").
    call_hostpython_via_targetpython = False


recipe = ReportLabRecipe()
