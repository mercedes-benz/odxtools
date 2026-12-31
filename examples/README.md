# Testing PDX File Generation

Every time, we add new functionality to the library, we have to test that the library is able to parse the pdx file
as well as generate the schematically correct pdx file. The below commands will help generate the PDX file and 
validate against the ODX schema.

```bash
python3 examples/mksomersaultpdx.py examples/somersault.pdx
unzip examples/somersault.pdx somersault.odx-d
xmllint --schema schema/odx.xsd --noout somersault.odx-d
rm -rf somersault.odx-d
```

You should see the below output for a successful validation.

```bash
$ xmllint --schema schema/odx.xsd --noout somersault.odx-d
somersault.odx-d validates
```

# Checking That a PDX File Is Written Without Losses

`pdxroundtrip.py` loads a PDX file, writes it, loads the result and prints every difference between the
two database objects. Its exit code is 1 if there are any. Data that is ignored when the PDX file is loaded
cannot be detected this way.

```bash
$ python3 examples/pdxroundtrip.py examples/somersault.pdx
0 difference(s) found in 'examples/somersault.pdx'
```
