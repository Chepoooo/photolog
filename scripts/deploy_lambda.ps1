<#
.SYNOPSIS
  Crea/actualiza la función Lambda de miniaturas y conecta el bucket S3.

.DESCRIPTION
  Antes de ejecutarlo necesitas:
    1. Un bucket S3 creado.
    2. Un rol IAM para Lambda (ver PLAN.md, paso 5).
    3. AWS CLI configurado con un usuario IAM (no root).

.EXAMPLE
  .\scripts\deploy_lambda.ps1 -BucketName photolog-fotos-1234 -RoleArn arn:aws:iam::123456789012:role/photolog-lambda-role
#>
param(
    [Parameter(Mandatory = $true)][string]$BucketName,
    [Parameter(Mandatory = $true)][string]$RoleArn,
    [string]$FunctionName = "photolog-thumbnail",
    [string]$Region = "us-east-1"
)

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$zip = Join-Path $root "build\thumbnail.zip"
$zipUri = "fileb://" + ($zip -replace "\\", "/")

if (-not (Test-Path $zip)) {
    Write-Host "No existe el zip, lo construyo..."
    & (Join-Path $PSScriptRoot "build_lambda.ps1")
}

$env:AWS_DEFAULT_REGION = $Region

Write-Host "1/5 Creando o actualizando la función $FunctionName..."
$exists = $true
try {
    aws lambda get-function --function-name $FunctionName --region $Region 2>$null | Out-Null
} catch {
    $exists = $false
}

if (-not $exists) {
    aws lambda create-function `
        --function-name $FunctionName `
        --runtime python3.13 `
        --handler handler.handler `
        --role $RoleArn `
        --zip-file $zipUri `
        --timeout 60 `
        --memory-size 512 `
        --region $Region
} else {
    aws lambda update-function-code --function-name $FunctionName --zip-file $zipUri --region $Region | Out-Null
    aws lambda wait function-updated --function-name $FunctionName --region $Region
}

$accountId = (aws sts get-caller-identity --query Account --output text)
$functionArn = "arn:aws:lambda:$($Region):$($accountId):function:$FunctionName"

Write-Host "2/5 Permiso para que S3 invoque la función..."
try {
    aws lambda add-permission `
        --function-name $FunctionName `
        --statement-id s3-invoke `
        --action lambda:InvokeFunction `
        --principal s3.amazonaws.com `
        --source-arn "arn:aws:s3:::$BucketName" `
        --source-account $accountId `
        --region $Region 2>$null | Out-Null
} catch {
    Write-Host "  (el permiso ya existía, seguimos)" -ForegroundColor DarkGray
}

Write-Host "3/5 Configurando la notificación del bucket..."
$config = @{
    LambdaFunctionConfigurations = @(
        @{
            LambdaFunctionArn = $functionArn
            Events            = @("s3:ObjectCreated:*")
            Filter            = @{ Key = @{ FilterRules = @(@{ Name = "prefix"; Value = "photos/" }) } }
        }
    )
} | ConvertTo-Json -Depth 10

$tmp = Join-Path $env:TEMP "photolog-notification.json"
Set-Content -Path $tmp -Value $config -Encoding utf8
aws s3api put-bucket-notification-configuration `
    --bucket $BucketName `
    --notification-configuration "file://$($tmp -replace '\\','/')" `
    --region $Region

Write-Host "4/5 Verificando..."
aws lambda get-function-configuration --function-name $FunctionName --query "[FunctionName,State,LastUpdateStatus]" --output table --region $Region
aws s3api get-bucket-notification-configuration --bucket $BucketName --region $Region

Write-Host "5/5 Listo. Sube una foto desde la app y revisa la carpeta thumbs/ en S3." -ForegroundColor Green
Write-Host "Logs: aws logs tail /aws/lambda/$FunctionName --follow --region $Region"
