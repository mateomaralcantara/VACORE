$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$py3=$false; if(Get-Command py -ErrorAction SilentlyContinue){ & py -3 --version *> $null; $py3=($LASTEXITCODE -eq 0) }
if($py3){ & py -3 -m unittest discover -s tests -v }
elseif(Get-Command python -ErrorAction SilentlyContinue){ & python -m unittest discover -s tests -v }
else{throw 'Instala Python 3.11 o posterior.'}
exit $LASTEXITCODE
