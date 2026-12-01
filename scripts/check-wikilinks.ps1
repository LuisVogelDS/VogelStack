#!/usr/bin/env pwsh
# ---------------------------------------------------------------------------
# check-wikilinks.ps1 — piso determinístico da malha de wikilinks.
#
# Valida wikilinks em todos os .md do repositório:
#   [[alvo]]            [[alvo|alias]]            [[alvo#secao]]            [[#secao]]
#
# Resolve o alvo por caminho relativo OU por basename (o menor caminho que
# identifica o arquivo sem ambiguidade). Ignora código (blocos cercados e
# inline) para não acusar exemplos.
#
# A âncora #secao só avisa, e não reprova: vale o texto do título (forma do
# Obsidian) ou o slug do GitHub (minúsculas e hífens), comparados só pelas
# letras e dígitos, sem acento, e vale também id="..." no arquivo-alvo.
# Entrou como aviso porque consumidores têm âncoras nas duas formas e
# algumas apontam para título que já mudou; reprovar de uma vez quebraria
# o CI deles.
#
# Exit 1 se houver qualquer wikilink quebrado; exit 0 caso contrário.
# Ver vogel-stack/operacao-leve.md e princípio nº 18.
#
# Uso em projeto que consome a stack como submódulo (sem copiar o script):
#   ./vogel-stack/scripts/check-wikilinks.ps1   # checa o PROJETO, não a stack
# Nesse caso os .md de vogel-stack/ ficam fora da checagem (lá a malha é
# responsabilidade da própria stack), mas continuam valendo como alvo: um
# link do projeto para vogel-stack/vogel-stack/principios resolve normalmente.
# ---------------------------------------------------------------------------
[CmdletBinding()]
param([string]$RepoPath)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

# Saída em UTF-8: no Windows o pwsh escreve no código de página do console, e
# quem lê por pipe (Git Bash, agente) recebe acento e símbolo trocados. O valor
# anterior volta no fim, para não mudar a sessão de quem chamou o script.
$saidaAnterior = [Console]::OutputEncoding
try { [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false) } catch { }

# Mesma regra de raiz do check-sync.ps1: vindo do submódulo, checar o
# SUPERPROJETO. Checar a raiz do submódulo daria um OK falso sobre o repo errado.
$consumidor = $false
$root =
    if ($RepoPath) { (Resolve-Path $RepoPath).Path }
    else {
        $cand  = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
        $super = (git -C $cand rev-parse --show-superproject-working-tree 2>$null)
        if ($LASTEXITCODE -eq 0 -and $super) { $consumidor = $true; (Resolve-Path $super).Path } else { $cand }
    }
Push-Location $root
try {
    $md = Get-ChildItem -Recurse -Filter *.md -File |
        Where-Object { ($_.FullName -replace '\\', '/') -notmatch '/(\.git|\.obsidian|node_modules)/' }
    # Alvos resolvem contra tudo; checam-se só os arquivos do próprio projeto.
    $scan = if ($consumidor) {
        @($md | Where-Object { ($_.FullName -replace '\\', '/') -notmatch '/vogel-stack/' })
    } else { @($md) }

    # Conjuntos de resolução (case-insensitive).
    $byPath = New-Object 'System.Collections.Generic.HashSet[string]'
    $byBase = New-Object 'System.Collections.Generic.HashSet[string]'
    $relOf  = @{}
    $arqPorCaminho = @{}   # caminho sem .md -> arquivo, para ler os títulos da âncora
    $arqPorNome    = @{}   # nome sem .md -> lista de arquivos
    foreach ($f in $md) {
        $rel = (((Resolve-Path -Relative $f.FullName) -replace '\\', '/') -replace '^\./', '')
        $noext = $rel -replace '\.md$', ''
        $nome = (($noext -split '/')[-1]).ToLowerInvariant()
        [void]$byPath.Add($noext.ToLowerInvariant())
        [void]$byBase.Add($nome)
        $relOf[$f.FullName] = $rel
        $arqPorCaminho[$noext.ToLowerInvariant()] = $f.FullName
        if (-not $arqPorNome.ContainsKey($nome)) { $arqPorNome[$nome] = New-Object System.Collections.Generic.List[string] }
        $arqPorNome[$nome].Add($f.FullName)
    }
    # Alvo que não é .md (script, SQL, planilha): vale se o arquivo existe no
    # repositório, pelo caminho ou pelo nome, como no Obsidian.
    $anyPath = New-Object 'System.Collections.Generic.HashSet[string]'
    $anyBase = New-Object 'System.Collections.Generic.HashSet[string]'
    foreach ($t in @(git -C $root ls-files 2>$null)) {
        [void]$anyPath.Add($t.ToLowerInvariant())
        [void]$anyBase.Add((($t -split '/')[-1]).ToLowerInvariant())
    }

    $bt = [char]96; $fence = "$bt$bt$bt"
    $fencePat  = "(?sm)^[ \t]*$fence.*?^[ \t]*$fence"   # blocos cercados (fence no início da linha)
    $inlinePat = "$bt[^$bt`n]*$bt"                       # código inline (sem cruzar linha)

    # Chave de comparação da âncora: só letras e dígitos, sem acento e em
    # minúsculas, para que "2b. Seção nova", "2b-seção-nova" e "2b secao nova"
    # caiam no mesmo título.
    function Get-Chave([string]$s) {
        $d = [regex]::Replace($s.Normalize([Text.NormalizationForm]::FormD), '\p{Mn}', '')
        return ([regex]::Replace($d, '[^\p{L}\p{Nd}]', '')).ToLowerInvariant()
    }
    $titulos = @{}
    function Get-Titulos([string]$arq) {
        if (-not $titulos.ContainsKey($arq)) {
            $set = New-Object 'System.Collections.Generic.HashSet[string]'
            $txt = Get-Content -Raw -LiteralPath $arq
            if ($txt) {
                $txt = [regex]::Replace($txt, $fencePat, '')
                foreach ($h in [regex]::Matches($txt, '(?m)^[ \t]{0,3}#{1,6}[ \t]+(.+?)[ \t#]*\r?$')) {
                    [void]$set.Add((Get-Chave $h.Groups[1].Value))
                }
                foreach ($h in [regex]::Matches($txt, '\b(?:id|name)="([^"]+)"')) {
                    [void]$set.Add((Get-Chave $h.Groups[1].Value))
                }
            }
            $titulos[$arq] = $set
        }
        # A vírgula impede o PowerShell de desenrolar o conjunto: com um título
        # só, voltaria uma string, e Contains passaria a procurar substring.
        return ,$titulos[$arq]
    }

    $broken = New-Object System.Collections.Generic.List[string]
    $semTitulo = New-Object System.Collections.Generic.List[string]
    $checked = 0
    foreach ($f in $scan) {
        $raw = Get-Content -Raw -LiteralPath $f.FullName
        if ($null -eq $raw) { continue }   # arquivo vazio
        $c = [regex]::Replace($raw, $fencePat, '')
        $c = [regex]::Replace($c, $inlinePat, '')
        foreach ($m in [regex]::Matches($c, '\[\[([^\]]+)\]\]')) {
            $inner  = $m.Groups[1].Value
            # Dentro de tabela o pipe do alias vem escapado: [[alvo\|alias]].
            $partes = (($inner -replace '\\\|', '|') -split '\|')[0] -split '#'
            $target = $partes[0].Trim()
            # [[alvo#a#b]] aponta para o subtítulo b; [[alvo#^id]] é bloco, e fica de fora.
            $ancora = if ($partes.Count -gt 1) { [uri]::UnescapeDataString($partes[-1].Trim()) } else { '' }
            $checked++
            $alvos = @()
            if ($target -eq '') {
                $alvos = @($f.FullName)   # [[#secao]]: link de seção na própria página
            } else {
                $norm = ($target -replace '\.md$', '').ToLowerInvariant()
                $base = ($norm -split '/')[-1]
                $ok = $byPath.Contains($norm) -or $byBase.Contains($base)
                if (-not $ok -and $base -match '\.[a-z0-9]+$') {
                    $ok = $anyPath.Contains($norm) -or $anyBase.Contains($base)
                }
                if (-not $ok) {
                    $broken.Add(("{0}: [[{1}]]" -f $relOf[$f.FullName], $inner))
                    continue
                }
                if ($arqPorCaminho.ContainsKey($norm)) { $alvos = @($arqPorCaminho[$norm]) }
                elseif ($arqPorNome.ContainsKey($base)) { $alvos = @($arqPorNome[$base]) }
            }
            if ($ancora -eq '' -or $ancora.StartsWith('^') -or $alvos.Count -eq 0) { continue }
            $chave = Get-Chave $ancora
            $achou = $false
            foreach ($a in $alvos) { if ((Get-Titulos $a).Contains($chave)) { $achou = $true; break } }
            if (-not $achou) {
                $semTitulo.Add(("{0}: [[{1}]]" -f $relOf[$f.FullName], $inner))
            }
        }
    }

    if ($semTitulo.Count -gt 0) {
        Write-Host "!  $($semTitulo.Count) âncora(s) sem título correspondente no alvo (aviso, não reprova):" -ForegroundColor Yellow
        $semTitulo | Sort-Object | ForEach-Object { Write-Host "   $_" -ForegroundColor Yellow }
    }

    if ($broken.Count -gt 0) {
        Write-Host "X  $($broken.Count) wikilink(s) quebrado(s) em $($scan.Count) arquivos:" -ForegroundColor Red
        $broken | Sort-Object | ForEach-Object { Write-Host "   $_" -ForegroundColor Red }
        exit 1
    }
    Write-Host "OK  $($scan.Count) arquivos, $checked wikilinks verificados, 0 quebrados." -ForegroundColor Green
    exit 0
}
finally {
    Pop-Location
    try { [Console]::OutputEncoding = $saidaAnterior } catch { }
}
