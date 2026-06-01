import importlib.util
spec = importlib.util.spec_from_file_location('mod','workspace/simple_temperature_converter.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(mod.convert_celsius_to_fahrenheit(100))
