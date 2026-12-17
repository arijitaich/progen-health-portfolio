# Test all ZIP codes from testcases.txt
$testResults = @()

# Test categories
$poorZips = @("24604", "75441", "70082", "39113", "25134")
$middleZips = @("10001", "60601", "30301", "77001", "33101", "98101", "85001", "20001", "90001", "32827")
$richZips = @("94027", "10007", "94105", "33480", "10282", "19035", "10280", "11962", "11005", "94028")

Write-Host "`nCOMPREHENSIVE ZIP CODE VALIDATION TEST`n" -ForegroundColor Cyan

function Test-ZipCode {
    param($zip, $expectedCategory)
    
    try {
        $response = Invoke-RestMethod "http://localhost:8002/api/v1/enrich-patient-simple?zip_code=$zip" -TimeoutSec 20
        
        $income = $response.social_determinants.income_level
        $medianIncome = $response.census_data.raw_census_data.median_household_income
        $education = $response.social_determinants.education_level
        $riskLevel = $response.census_data.area_statistics.area_risk_level
        $segment = $response.insurance_analytics.population_segmentation.segment
        
        $issues = @()
        
        # Validation
        if ($expectedCategory -eq "poor") {
            if ($income -ne "low" -and $income -ne "middle") { $issues += "Income should be low/middle" }
            if ($riskLevel -ne "high" -and $riskLevel -ne "critical") { $issues += "Risk should be high/critical" }
            if ($medianIncome -gt 50000) { $issues += "Income too high" }
        }
        
        if ($expectedCategory -eq "rich") {
            if ($income -ne "upper_middle" -and $income -ne "high") { $issues += "Income should be upper_middle/high" }
            if ($medianIncome -lt 80000) { $issues += "Income too low" }
            if ($segment -eq "complex_high_risk") { $issues += "Should not be high risk" }
        }
        
        $result = [PSCustomObject]@{
            ZIP = $zip
            Category = $expectedCategory
            Income = $income
            MedianIncome = $medianIncome
            Education = $education
            RiskLevel = $riskLevel
            Segment = $segment
            Issues = ($issues -join "; ")
        }
        
        return $result
        
    } catch {
        return [PSCustomObject]@{
            ZIP = $zip
            Category = $expectedCategory
            Issues = "ERROR: $($_.Exception.Message)"
        }
    }
}

# Test POOR ZIPs
Write-Host "POOR ZIP CODES (Expected: low income, high risk)" -ForegroundColor Red
foreach ($zip in $poorZips) {
    Write-Host "Testing $zip..." -NoNewline
    $result = Test-ZipCode $zip "poor"
    $testResults += $result
    if ($result.Issues) {
        Write-Host " WARN: $($result.Issues)" -ForegroundColor Yellow
    } else {
        Write-Host " OK" -ForegroundColor Green
    }
}

# Test MIDDLE CLASS ZIPs
Write-Host "`nMIDDLE CLASS ZIP CODES (Expected: middle income, moderate risk)" -ForegroundColor Yellow
foreach ($zip in $middleZips) {
    Write-Host "Testing $zip..." -NoNewline
    $result = Test-ZipCode $zip "middle"
    $testResults += $result
    if ($result.Issues) {
        Write-Host " WARN: $($result.Issues)" -ForegroundColor Yellow
    } else {
        Write-Host " OK" -ForegroundColor Green
    }
}

# Test RICH ZIPs
Write-Host "`nRICH ZIP CODES (Expected: high income, low risk)" -ForegroundColor Green
foreach ($zip in $richZips) {
    Write-Host "Testing $zip..." -NoNewline
    $result = Test-ZipCode $zip "rich"
    $testResults += $result
    if ($result.Issues) {
        Write-Host " WARN: $($result.Issues)" -ForegroundColor Yellow
    } else {
        Write-Host " OK" -ForegroundColor Green
    }
}

# Summary
Write-Host "`nTEST SUMMARY`n" -ForegroundColor Cyan

$testResults | Where-Object { $_.Issues } | Format-Table ZIP, Category, Income, MedianIncome, RiskLevel, Issues -AutoSize

$totalTests = $testResults.Count
$passedTests = ($testResults | Where-Object { -not $_.Issues }).Count
$failedTests = $totalTests - $passedTests

Write-Host "`nTotal: $totalTests | Passed: $passedTests | Failed: $failedTests" -ForegroundColor $(if($failedTests -eq 0){"Green"}else{"Yellow"})

# Export
$testResults | Export-Csv "test_results.csv" -NoTypeInformation
Write-Host "Results exported to: test_results.csv`n" -ForegroundColor Cyan
