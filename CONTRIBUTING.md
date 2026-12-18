# Contributing

To reproduce the default experiment, use Python 3.12 or 3.13 and a clean virtual environment. The example and automated tests do not need a market data account.

```sh
python -m pip install -r requirements.txt ruff==0.17.8
ruff format .
ruff check .
python -m unittest discover -s tests -v
python -m stocklab
```

For a bug report, include the command, Python version, package versions, expected result and a small **synthetic** reproduction. Remove credentials, personal paths, file names, licensed data and private company information. Security issues should be reported privately through GitHub’s security reporting feature when available.

For a new forecasting rule, describe its information cutoff, label, transaction assumptions and comparison baseline. Add a test that fails if the rule sees unsettled outcomes. If a change alters scores, explain why and identify the evaluation data you have already inspected.

Keep pull requests focused. By contributing, you agree to license your contribution under the [MIT license](LICENSE). Only submit material that you have permission to share.
