# Use the existing Docker-local PostgreSQL socket. No port, password or Windows PostgreSQL required.
param([string]$Sql, [switch]$Operator)
$ErrorActionPreference = 'Stop'
$role = if ($Operator) { 'aegis_operator' } else { 'aegis_reader' }
if ($Sql) {
    docker exec aegis-storage-postgres-1 psql -X -v ON_ERROR_STOP=1 -P pager=off -U $role -d aegis -c $Sql
} else {
    docker exec -it aegis-storage-postgres-1 psql -X -P pager=off -U $role -d aegis
}
if ($LASTEXITCODE) { throw "Query failed as $role." }
