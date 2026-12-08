param([int]$Port=3015,[switch]$NoBrowser)
$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$argsList=@('start.py','--port',"$Port")
if($NoBrowser){$argsList+='--no-browser'}
$py3=$false; if(Get-Command py -ErrorAction SilentlyContinue){ & py -3 --version *> $null; $py3=($LASTEXITCODE -eq 0) }
if($py3){ & py -3 @argsList }
elseif(Get-Command python -ErrorAction SilentlyContinue){ & python @argsList }
else{throw 'Instala Python 3.11 o posterior desde python.org.'}
exit $LASTEXITCODE
