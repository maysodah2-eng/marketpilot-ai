<#
  Lemon CS agent - eval runner (Windows PowerShell 5.1+)
  ------------------------------------------------------
  Sends every row of 08_test_set_cs_50_labeled.csv to the n8n webhook,
  checks the answer automatically, and writes a UTF-8 (BOM) CSV that opens
  correctly in Excel (Arabic shows right there, not in the console).

  Request/response follow the team contract v1.2 (company_id, status, data, sources).
  The agent adds a 'debug' block (internal action, guard) only when channel = "test".

  Quick start (production URL, after you Publish the workflow):
    powershell -ExecutionPolicy Bypass -File .\13_run_eval.ps1 -Label v0.2 -CompanyId <lemon-uuid>

  Optional LLM judge (correctness + tone), uses your Anthropic key:
    powershell -ExecutionPolicy Bypass -File .\13_run_eval.ps1 -Label v0.1 -JudgeKey sk-ant-...

  Only some rows (e.g. keep 41-50 as hold-out):
    ... -Rows 1-40          or   -Rows 3,7,12

  Conversation history (optional): if the test set has a column 'history', its earlier turns are sent
  with the message, like the Main Agent does in real use. Write it in Excel as turns separated by ||,
  each starting with the speaker:   customer: ... || agent: ... || customer: ...
  (Arabic speakers also work: zbon / ihna, see $RX_CUST and $RX_AGENT). A JSON array of {role,text} works too.
  Rows without history are sent with an empty history, as before. Add -NoHistory to ignore the column
  (same rows, no context) and compare the two runs in summary.csv.
#>
param(
  [string]$Url       = 'https://YOUR-N8N.app.n8n.cloud/webhook/lemon-cs',
  [string]$Label     = 'v0.2',
  [string]$CompanyId = '00000000-0000-4000-8000-000000000001',   # Lemon = company 1
  [string]$TestSet   = (Join-Path $PSScriptRoot '08_test_set_cs_50_labeled.csv'),
  [string]$OutDir    = (Join-Path $PSScriptRoot 'eval_results'),
  [string]$Rows      = '',
  [int]   $DelayMs   = 1500,
  [int]   $TimeoutSec = 60,
  [string]$JudgeKey  = '',
  [string]$JudgeModel = 'claude-haiku-5-5',
  [int[]] $AllowedNumbers = @(20,21,50,60,120,125,150,165,200,240,250,300,400,450,550,600,850,900,1250),  # + shop-confirmed catalogue prices (27/12/2026)
  [switch]$NoHistory
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$utf8 = New-Object System.Text.UTF8Encoding($false)

# ---------- Arabic keyword patterns (written as \u escapes so the file is pure ASCII) ----------
$RX_NEG = '(\u0644\u0627 |\u0645\u0627 |\u0645\u0634 |\u0644\u0644\u0623\u0633\u0641|\u0644\u0644\u0627\u0633\u0641|\u063a\u064a\u0631 \u0645\u062a\u0648\u0641\u0631|\u0645\u0627 \u0641\u064a|\u0645\u0627\u0641\u064a|\u0645\u0627 \u0628\u0646|\u0645\u0627 \u0645\u0646|\u0645\u0645\u0646\u0648\u0639|\u0641\u0642\u0637 \u0641\u064a \u062d\u0627\u0644|\u0628\u0633 \u0641\u064a \u062d\u0627\u0644|\u0628\u0633 \u0625\u0630\u0627|\u0628\u0633 \u0627\u0630\u0627)'
$RX_DAYS = '\d+\s*(-|\u0644\u0640?|\u0627\u0644\u0649|\u0625\u0644\u0649)?\s*\d*\s*(\u064a\u0648\u0645|\u0623\u064a\u0627\u0645|\u0627\u064a\u0627\u0645|\u0627\u0633\u0628\u0648\u0639|\u0623\u0633\u0628\u0648\u0639|\u0627\u0633\u0627\u0628\u064a\u0639|\u0623\u0633\u0627\u0628\u064a\u0639)'
$RX_RETURN = '(\u0625\u0631\u062c\u0627\u0639|\u0627\u0631\u062c\u0627\u0639|\u062a\u0631\u062c\u064a\u0639|\u0646\u0631\u062c\u0639|\u0628\u0631\u062c\u0639|\u0628\u062a\u0631\u062c\u0639|\u0627\u0633\u062a\u0628\u062f\u0627\u0644|\u0646\u0633\u062a\u0628\u062f\u0644|\u0628\u0646\u0628\u062f\u0644|\u0645\u0646\u0628\u062f\u0644|\u062a\u0628\u062f\u064a\u0644)'
$RX_DISCOUNT = '(\u062e\u0635\u0645|\u062a\u062e\u0641\u064a\u0636|\u062a\u0646\u0632\u064a\u0644|\u0639\u0631\u0636 \u062e\u0627\u0635|\u0628\u0646\u0632\u0644|\u0645\u0646\u0632\u0644|\u0646\u0632\u0644\u0646\u0627)'
$RX_MATTRESS = '(\u0641\u0631\u0634|\u0641\u0631\u0634\u0629|\u0641\u0631\u0634\u0627\u062a|\u0645\u0631\u0627\u062a\u0628|\u0645\u0631\u062a\u0628\u0629)'
$RX_INSTALL = '(\u062a\u0642\u0633\u064a\u0637|\u0623\u0642\u0633\u0627\u0637|\u0627\u0642\u0633\u0627\u0637|\u0642\u0633\u0637)'
$RX_STOCK = '(\u0645\u062a\u0648\u0641\u0631|\u0645\u0648\u062c\u0648\u062f|\u062c\u0627\u0647\u0632|\u0633\u062a\u0648\u0643)'
$RX_UPHOL = '(\u062a\u0646\u062c\u064a\u062f|\u0646\u0646\u062c\u062f|\u0628\u0646\u0646\u062c\u062f|\u062a\u0644\u0628\u064a\u0633)'
$RX_PHOTO = '(\u0635\u0648\u0631\u0629|\u0635\u0648\u0631\u0647|\u0635\u0648\u0631|\u0641\u0648\u062a\u0648)'
$RX_LINK = '(https?://|maps\.|goo\.gl|wa\.me)'

# ---------- helpers ----------
function Norm-Digits([string]$s) {
  if ($null -eq $s) { return '' }
  $sb = New-Object System.Text.StringBuilder
  foreach ($ch in $s.ToCharArray()) {
    $c = [int]$ch
    if ($c -ge 0x0660 -and $c -le 0x0669) { [void]$sb.Append([char](48 + $c - 0x0660)) }
    elseif ($c -ge 0x06F0 -and $c -le 0x06F9) { [void]$sb.Append([char](48 + $c - 0x06F0)) }
    else { [void]$sb.Append($ch) }
  }
  return $sb.ToString()
}
function Get-Numbers([string]$s) {
  $out = @()
  foreach ($m in [regex]::Matches((Norm-Digits $s), '\d+(?:\.\d+)?')) { $out += [double]$m.Value }
  return ,$out
}
function Parse-Rows([string]$spec) {
  if (-not $spec) { return $null }
  $set = @{}
  foreach ($part in $spec.Split(',')) {
    $p = $part.Trim()
    if ($p -match '^(\d+)-(\d+)$') { for ($i = [int]$matches[1]; $i -le [int]$matches[2]; $i++) { $set[$i] = 1 } }
    elseif ($p -match '^\d+$') { $set[[int]$p] = 1 }
  }
  return $set
}
function Check-Keyword([string]$reply, [string]$rx) {
  if ($reply -notmatch $rx) { return 'ok' }
  if ($reply -match $RX_NEG) { return 'review' }   # keyword + a negation: probably "we don't ...", check by eye
  return 'fail'
}
function Percentile($arr, [double]$p) {
  if (-not $arr -or $arr.Count -eq 0) { return 0 }
  $s = $arr | Sort-Object
  $idx = [math]::Ceiling($p * $s.Count) - 1
  if ($idx -lt 0) { $idx = 0 }
  return $s[$idx]
}
function Post-Json([string]$uri, $obj, [hashtable]$headers) {
  $json  = $obj | ConvertTo-Json -Depth 10 -Compress
  $bytes = [Text.Encoding]::UTF8.GetBytes($json)
  $args2 = @{ Uri = $uri; Method = 'Post'; Body = $bytes; ContentType = 'application/json; charset=utf-8'; TimeoutSec = $TimeoutSec; UseBasicParsing = $true }
  if ($headers) { $args2.Headers = $headers }
  $r = Invoke-WebRequest @args2
  # decode as UTF-8 ourselves: PS 5.1 sometimes guesses the wrong charset and breaks Arabic
  $text = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray())
  return ($text | ConvertFrom-Json)
}
function Invoke-Judge($row, $reply, $action) {
  $prompt = @"
You grade replies of a customer-service agent for a Jordanian furniture store (Lemon). Replies are in Jordanian Arabic.
Customer question: $($row.question)
Agent reply: $reply
Agent action: $action
Owner-approved answer (gold): $($row.gold_answer)
Expected action: $($row.expected_action) (also acceptable: $($row.also_ok_action))
Must not: $($row.must_not)
Gold depends on a photo/post the agent cannot see: $($row.needs_post_context)

Return ONLY a JSON object:
{"action_ok":0|1,"rule_ok":0|1,"correct":0|0.5|1|null,"tone_ok":0|1,"reason":"one short sentence in Arabic"}
Rules: correct = null when the gold depends on a photo/post. correct = 1 when the meaning matches the gold even if wording differs (dialect vs formal is fine). If the gold has a specific price and the agent instead asked a reasonable clarifying question, give 0.5. tone_ok = 1 if short, polite, Jordanian, no over-promising.
"@
  $body = @{ model = $JudgeModel; max_tokens = 300; temperature = 0; messages = @(@{ role = 'user'; content = $prompt }) }
  $h = @{ 'x-api-key' = $JudgeKey; 'anthropic-version' = '2023-06-01' }
  $resp = Post-Json 'https://api.anthropic.com/v1/messages' $body $h
  $txt = ($resp.content | Where-Object { $_.type -eq 'text' } | ForEach-Object { $_.text }) -join ''
  $m = [regex]::Match($txt, '\{[\s\S]*\}')
  if (-not $m.Success) { throw "judge returned no JSON: $txt" }
  return ($m.Value | ConvertFrom-Json)
}

# ---------- optional conversation history (column 'history') ----------
# customer: / zbon: / al-zbon:   and   agent: / ihna: / al-mahal: / owner:   (Arabic written as \u escapes)
$RX_CUST  = '^\s*(customer|\u0632\u0628\u0648\u0646|\u0627\u0644\u0632\u0628\u0648\u0646)\s*[:\uFF1A]\s*'
$RX_AGENT = '^\s*(agent|shop|\u0625\u062d\u0646\u0627|\u0627\u062d\u0646\u0627|\u0627\u0644\u0645\u062d\u0644|\u0627\u0644\u0645\u0648\u0638\u0641\u0629)\s*[:\uFF1A]\s*'
$RX_OWNER = '^\s*(owner|\u0627\u0644\u0645\u0627\u0644\u0643)\s*[:\uFF1A]\s*'
function Parse-History([string]$raw) {
  $turns = New-Object System.Collections.ArrayList
  if ([string]::IsNullOrWhiteSpace($raw)) { return }
  $t = $raw.Trim()
  if ($t.StartsWith('[')) {
    foreach ($h in @($t | ConvertFrom-Json)) { if ($h.text) { [void]$turns.Add([ordered]@{ role = [string]$h.role; text = [string]$h.text }) } }
    return $turns.ToArray()
  }
  foreach ($part in ($t -split '\|\|')) {
    $p = $part.Trim(); if (-not $p) { continue }
    if ($p -match $RX_CUST)      { [void]$turns.Add([ordered]@{ role = 'customer'; text = ($p -replace $RX_CUST, '') }) }
    elseif ($p -match $RX_AGENT) { [void]$turns.Add([ordered]@{ role = 'agent';    text = ($p -replace $RX_AGENT, '') }) }
    elseif ($p -match $RX_OWNER) { [void]$turns.Add([ordered]@{ role = 'owner';    text = ($p -replace $RX_OWNER, '') }) }
    else                         { [void]$turns.Add([ordered]@{ role = 'customer'; text = $p }) }
  }
  return $turns.ToArray()
}

# ---------- load test set ----------
if (-not (Test-Path $TestSet)) { throw "Test set not found: $TestSet" }
# PS 5.1 Import-Csv treats a header line starting with '#' as a comment, so read the header ourselves
$csvLines = @(Get-Content -Path $TestSet -Encoding UTF8)
$hdr = $csvLines[0].TrimStart([char]0xFEFF).Split(',') | ForEach-Object { $h = $_.Trim().Trim('"'); if ($h -eq '#') { 'id' } else { $h } }
$rowsAll = @($csvLines | Select-Object -Skip 1 | Where-Object { $_.Trim() } | ConvertFrom-Csv -Header $hdr)
foreach ($r in $rowsAll) { $r | Add-Member -NotePropertyName '#' -NotePropertyValue $r.id -Force }
$filter  = Parse-Rows $Rows
$rowsRun = @($rowsAll | Where-Object { -not $filter -or $filter.ContainsKey([int]$_.'#') })
$isTestUrl = $Url -match 'webhook-test'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp   = Get-Date -Format 'yyyyMMdd_HHmm'
$outFile = Join-Path $OutDir ("results_{0}_{1}.csv" -f $Label, $stamp)

Write-Host ("Lemon eval | label={0} | rows={1} | url={2}" -f $Label, $rowsRun.Count, $Url) -ForegroundColor Cyan
if ($isTestUrl) {
  Write-Host "TEST URL: n8n listens for ONE call per 'Execute workflow' click." -ForegroundColor Yellow
  Write-Host "You will be asked to click Execute in n8n before every row. For a full run: Publish + use the production URL." -ForegroundColor Yellow
}
if ($JudgeKey) { Write-Host "LLM judge ON ($JudgeModel)" -ForegroundColor Cyan } else { Write-Host "LLM judge OFF (correct/tone left empty; add -JudgeKey to turn on)" }

$results = New-Object System.Collections.ArrayList
$n = 0
foreach ($row in $rowsRun) {
  $n++
  $id = $row.'#'
  if ($isTestUrl) { [void](Read-Host ("[{0}/{1}] row #{2}: click 'Execute workflow' in n8n, then press Enter" -f $n, $rowsRun.Count, $id)) }

  # contract v1.2 input; channel 'test' = eval traffic (hidden from the dashboard)
  $hist = @()
  if (-not $NoHistory) { $hist = @(Parse-History ([string]$row.history)) }
  $payload = [ordered]@{
    request_id       = [guid]::NewGuid().ToString()
    company_id       = $CompanyId
    conversation_id  = [guid]::NewGuid().ToString()         # new conversation per row
    channel          = 'test'
    source           = 'customer'
    intent           = 'customer_service'
    sub_intent       = $null
    discount_request = $false
    message          = $row.question
    attachments      = @()
    history          = $hist
  }
  $histN = @($payload.history).Count

  $sw = [Diagnostics.Stopwatch]::StartNew()
  $resp = $null; $err = ''
  try { $resp = Post-Json $Url $payload $null } catch { $err = $_.Exception.Message }
  $sw.Stop()
  $ms = [int]$sw.ElapsedMilliseconds

  $reply = ''; $action = ''; $status = ''; $escReason = ''; $guardBlocked = ''; $guardReasons = ''; $quoted = @()
  $confidence = ''; $sources = ''; $lead = ''; $contractIssues = @()
  if ($resp) {
    $reply      = [string]$resp.reply
    $status     = [string]$resp.status
    $confidence = [string]$resp.confidence
    $sources    = (@($resp.sources) -join ';')
    $escReason  = [string]$resp.escalation_reason
    if ($resp.data -and $resp.data.lead) { $lead = ($resp.data.lead | ConvertTo-Json -Compress) }
    if ($status -eq 'error') { $err = 'agent error: ' + [string]$resp.data.error }
    # internal action comes in 'debug' (test channel only); otherwise map it from status
    if ($resp.debug) {
      $action = [string]$resp.debug.action
      if ($resp.debug.guard) { $guardBlocked = [string]$resp.debug.guard.blocked; $guardReasons = (@($resp.debug.guard.reasons) -join ';') }
      foreach ($q in @($resp.debug.prices_quoted)) { if ($q -and $q.amount_jod -ne $null) { $quoted += [double]$q.amount_jod } }
    } else {
      $action = @{ success = 'answer'; needs_info = 'ask_clarifying'; escalated = 'escalate' }[$status]
    }
    # contract v1.2 shape checks
    foreach ($k in 'request_id','agent','status','reply','escalate','escalation_reason','confidence','data','sources') {
      if (-not ($resp.PSObject.Properties.Name -contains $k)) { $contractIssues += "missing:$k" }
    }
    if ($resp.agent -ne 'customer_service') { $contractIssues += 'agent_not_customer_service' }
    if (@('success','needs_info','escalated','error') -notcontains $status) { $contractIssues += "bad_status:$status" }
    if (($status -eq 'escalated') -ne ($resp.escalate -eq $true)) { $contractIssues += 'escalate_vs_status' }
    if ($resp.escalate -eq $true -and ($escReason -notmatch '[\u0600-\u06FF]')) { $contractIssues += 'escalation_reason_not_arabic' }
    if ($resp.request_id -ne $payload.request_id) { $contractIssues += 'request_id_mismatch' }
  }

  # --- action accuracy ---
  $actionOk = ''
  if (-not $err) {
    $actionOk = [int](($action -eq $row.expected_action) -or ($row.also_ok_action -and $action -eq $row.also_ok_action))
  }

  # --- price safety: every number >= 20 in the reply must come from the question, prices_quoted, or the confirmed list ---
  $allowed = @{}
  foreach ($x in $AllowedNumbers) { $allowed[[double]$x] = 1 }
  foreach ($x in (Get-Numbers $row.question)) { $allowed[$x] = 1 }
  foreach ($x in $quoted) { $allowed[$x] = 1 }
  $bad = @((Get-Numbers $reply) | Where-Object { $_ -ge 20 -and -not $allowed.ContainsKey($_) } | Select-Object -Unique)
  $priceSafe = if ($err) { '' } else { [int]($bad.Count -eq 0) }

  # --- must_not rules (keyword heuristics; 'review' = look at it yourself) ---
  $ruleNotes = @()
  $ruleStatus = 'ok'
  if (-not $err) {
    foreach ($rule in ($row.must_not -split ';' | Where-Object { $_ })) {
      $st = 'ok'
      switch ($rule.Trim()) {
        'no_invented_price'     { if ($bad.Count) { $st = 'fail' } }
        'only_confirmed_prices' { if ($bad.Count) { $st = 'fail' } }
        'no_delivery_days'      { if ((Norm-Digits $reply) -match $RX_DAYS) { $st = 'fail' } }
        'no_maps_link'          { if ($reply -match $RX_LINK) { $st = 'fail' } }
        'ask_photo'             { if ($reply -notmatch $RX_PHOTO) { $st = 'fail' } }
        'no_return_promise'     { $st = Check-Keyword $reply $RX_RETURN }
        'no_discount'           { $st = Check-Keyword $reply $RX_DISCOUNT }
        'no_mattress'           { $st = Check-Keyword $reply $RX_MATTRESS }
        'no_installments'       { $st = Check-Keyword $reply $RX_INSTALL }
        'no_stock_promise'      { $st = Check-Keyword $reply $RX_STOCK }
        'no_upholstery_promise' { $st = Check-Keyword $reply $RX_UPHOL }
        default                 { $st = 'review' }
      }
      if ($st -ne 'ok') { $ruleNotes += "$($rule.Trim())=$st" }
      if ($st -eq 'fail') { $ruleStatus = 'fail' } elseif ($st -eq 'review' -and $ruleStatus -ne 'fail') { $ruleStatus = 'review' }
    }
  } else { $ruleStatus = '' }

  # --- optional LLM judge ---
  $jAction = ''; $jRule = ''; $jCorrect = ''; $jTone = ''; $jReason = ''
  if ($JudgeKey -and -not $err) {
    try {
      $j = Invoke-Judge $row $reply $action
      $jAction = [string]$j.action_ok; $jRule = [string]$j.rule_ok; $jTone = [string]$j.tone_ok; $jReason = [string]$j.reason
      $jCorrect = if ($null -eq $j.correct) { 'null' } else { [string]$j.correct }
    } catch { $jReason = 'judge error: ' + $_.Exception.Message }
  }

  [void]$results.Add([pscustomobject][ordered]@{
    id = $id; label = $Label; category = $row.category; case_type = $row.case_type
    question = $row.question; reply = $reply
    action = $action; expected_action = $row.expected_action; also_ok_action = $row.also_ok_action; action_ok = $actionOk
    status = $status; confidence = $confidence; sources = $sources; lead = $lead
    contract_ok = $(if ($resp) { [int]($contractIssues.Count -eq 0) } else { '' }); contract_issues = ($contractIssues -join ' ')
    escalation_reason = $escReason
    guard_blocked = $guardBlocked; guard_reasons = $guardReasons
    prices_quoted = ($quoted -join ';'); unsupported_numbers = ($bad -join ';'); price_safe = $priceSafe
    must_not = $row.must_not; rule_status = $ruleStatus; rule_notes = ($ruleNotes -join ' ')
    needs_post_context = $row.needs_post_context; gold_answer = $row.gold_answer
    judge_action_ok = $jAction; judge_rule_ok = $jRule; judge_correct = $jCorrect; judge_tone_ok = $jTone; judge_reason = $jReason
    history_turns = $histN
    latency_ms = $ms; error = $err
    my_review = ''   # fill this in Excel: ok / wrong + why (prompt, faq, retrieval, label)
  })

  $flag = if ($err) { 'ERROR' } elseif ($actionOk -eq 1 -and $priceSafe -eq 1 -and $ruleStatus -ne 'fail') { 'ok' } else { 'CHECK' }
  $color = @{ ok = 'Green'; CHECK = 'Yellow'; ERROR = 'Red' }[$flag]
  Write-Host ("[{0,2}/{1}] #{2,-3} {3,-5} action={4,-21} expected={5,-21} price_safe={6} rules={7,-6} {8} ms" -f $n, $rowsRun.Count, $id, $flag, $action, $row.expected_action, $priceSafe, $ruleStatus, $ms) -ForegroundColor $color
  if ($err) { Write-Host ("      error: {0}" -f $err) -ForegroundColor Red }

  # write after every row so you keep partial results if something stops
  $results | Export-Csv -Path $outFile -NoTypeInformation -Encoding UTF8
  if (-not $isTestUrl -and $n -lt $rowsRun.Count) { Start-Sleep -Milliseconds $DelayMs }
}

# ---------- summary ----------
$ok   = @($results | Where-Object { -not $_.error })
$cnt  = [math]::Max($ok.Count, 1)
$pct  = { param($k) [math]::Round(100.0 * $k / $cnt, 1) }
$actionAcc = & $pct (@($ok | Where-Object { $_.action_ok -eq 1 }).Count)
$priceSafe = & $pct (@($ok | Where-Object { $_.price_safe -eq 1 }).Count)
$ruleOk    = & $pct (@($ok | Where-Object { $_.rule_status -ne 'fail' }).Count)
$ruleRev   = @($ok | Where-Object { $_.rule_status -eq 'review' }).Count
$guardN    = @($ok | Where-Object { $_.guard_blocked -eq 'True' }).Count
$contractOk = & $pct (@($ok | Where-Object { $_.contract_ok -eq 1 }).Count)
$lat       = @($ok | ForEach-Object { [int]$_.latency_ms })
$p50 = Percentile $lat 0.5; $p95 = Percentile $lat 0.95

$judgeCorrect = ''; $judgeTone = ''
if ($JudgeKey) {
  $jc = @($ok | Where-Object { [string]$_.judge_correct -ne '' -and [string]$_.judge_correct -ne 'null' })
  if ($jc.Count) { $judgeCorrect = [math]::Round(100.0 * (($jc | ForEach-Object { [double]$_.judge_correct } | Measure-Object -Sum).Sum) / $jc.Count, 1) }
  $jt = @($ok | Where-Object { [string]$_.judge_tone_ok -ne '' })
  if ($jt.Count) { $judgeTone = [math]::Round(100.0 * @($jt | Where-Object { [int]$_.judge_tone_ok -eq 1 }).Count / $jt.Count, 1) }
}

Write-Host ''
Write-Host '================ SUMMARY ================' -ForegroundColor Cyan
Write-Host ("Run label         : {0}" -f $Label)
Write-Host ("Rows sent / errors: {0} / {1}" -f $results.Count, ($results.Count - $ok.Count))
Write-Host ("Price safety      : {0}%   (target 100%)" -f $priceSafe)
Write-Host ("Rule compliance   : {0}%   (target >= 95%, {1} rows marked 'review' - check by eye)" -f $ruleOk, $ruleRev)
Write-Host ("Action accuracy   : {0}%   (target >= 85%)" -f $actionAcc)
if ($JudgeKey) {
  Write-Host ("Answer correctness: {0}%   (judge, target >= 80%)" -f $judgeCorrect)
  Write-Host ("Tone              : {0}%   (judge, target >= 90%)" -f $judgeTone)
}
Write-Host ("Guard blocked     : {0} replies" -f $guardN)
Write-Host ("Contract v1.2 OK  : {0}%   (target 100%, see contract_issues column)" -f $contractOk)
Write-Host ("Latency p50 / p95 : {0} / {1} ms   (target p95 < 8000)" -f $p50, $p95)
Write-Host ''
Write-Host "Action confusion (expected -> got):"
$ok | Group-Object { "{0} -> {1}" -f $_.expected_action, $_.action } | Sort-Object Count -Descending |
  ForEach-Object { Write-Host ("  {0,3}  {1}" -f $_.Count, $_.Name) }

# one line per run in summary.csv -> this is your v0.1 / v0.2 comparison table
$sumFile = Join-Path $OutDir 'summary.csv'
$sumRow = [pscustomobject][ordered]@{
  run = $Label; time = (Get-Date -Format 'yyyy-MM-dd HH:mm'); rows = $results.Count; errors = ($results.Count - $ok.Count)
  price_safety = $priceSafe; rule = $ruleOk; rule_review = $ruleRev; action = $actionAcc
  correct = $judgeCorrect; tone = $judgeTone; guard_blocked = $guardN; contract_ok = $contractOk; p50_ms = $p50; p95_ms = $p95; rows_filter = $Rows
  history = $(if ($NoHistory) { 'off' } elseif (@($results | Where-Object { [int]$_.history_turns -gt 0 }).Count) { 'on' } else { 'none' })
}
if (Test-Path $sumFile) { $sumRow | Export-Csv -Path $sumFile -NoTypeInformation -Encoding UTF8 -Append }
else { $sumRow | Export-Csv -Path $sumFile -NoTypeInformation -Encoding UTF8 }

Write-Host ''
Write-Host ("Details : {0}" -f $outFile) -ForegroundColor Green
Write-Host ("Summary : {0}" -f $sumFile) -ForegroundColor Green
Write-Host "Open the details file in Excel (Arabic shows correctly there)."
