[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidatePattern('^([01]\d|2[0-3]):[0-5]\d$')]
    [string]$Time = '09:00',
    [string]$TaskName = 'ETL-Vendas-Portfolio'
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).ProviderPath
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Crie o ambiente .venv e instale o projeto antes de registrar a tarefa.'
}
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    throw "A tarefa '$TaskName' ja existe. Escolha outro nome para preservar a configuracao existente."
}
$action = New-ScheduledTaskAction -Execute $pythonPath -WorkingDirectory $projectRoot -Argument '-m etl_automacao --input data/raw --output data/processed'
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
if ($PSCmdlet.ShouldProcess($TaskName, "Registrar ETL diario as $Time na conta atual")) {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description 'ETL de dados ficticios de vendas; consulta SQLite local por padrao.' | Out-Null
    Write-Output "Tarefa registrada: $TaskName. O computador deve estar ligado e a conta disponivel no horario."
}
