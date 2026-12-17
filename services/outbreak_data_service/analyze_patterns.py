import json
from collections import defaultdict

with open('outbreak_data_10001.json', 'r') as f:
    data = json.load(f)

mt = data['monthly_outbreak_data']

print('='*70)
print('OUTBREAK PATTERN SUMMARY - ZIP 10001 (20 Years)')
print('='*70)

# Build quarterly totals by disease
quarterly = defaultdict(lambda: {'Q1': 0, 'Q2': 0, 'Q3': 0, 'Q4': 0})
annual_peaks = defaultdict(list)

for month_key, month_data in mt.items():
    year, month = month_key.split('-')
    year, month = int(year), int(month)
    quarter = 'Q1' if month <= 3 else 'Q2' if month <= 6 else 'Q3' if month <= 9 else 'Q4'
    
    if 'diseases' in month_data:
        for disease, cases in month_data['diseases'].items():
            quarterly[disease][quarter] += cases
            annual_peaks[disease].append((year, month, cases))

# Show seasonal patterns
print('\n=== SEASONAL PATTERNS (by Quarter) ===')
header = '%-25s %12s %12s %12s %12s  %s' % ('Disease', 'Q1(Jan-Mar)', 'Q2(Apr-Jun)', 'Q3(Jul-Sep)', 'Q4(Oct-Dec)', 'Peak')
print(header)
print('-' * 90)

top_diseases = sorted(quarterly.items(), key=lambda x: sum(x[1].values()), reverse=True)[:15]
for disease, q in top_diseases:
    total = sum(q.values())
    peak_q = max(q.items(), key=lambda x: x[1])
    peak_pct = peak_q[1] / total * 100 if total > 0 else 0
    row = '%-25s %12s %12s %12s %12s  %s (%d%%)' % (
        disease[:24], 
        '{:,}'.format(q['Q1']), 
        '{:,}'.format(q['Q2']), 
        '{:,}'.format(q['Q3']), 
        '{:,}'.format(q['Q4']),
        peak_q[0], int(peak_pct)
    )
    print(row)

# Identify strong seasonal patterns
print('\n=== STRONGLY SEASONAL DISEASES (>50% in one quarter) ===')
seasonal_diseases = []
for disease, q in quarterly.items():
    total = sum(q.values())
    if total >= 20:  # At least 20 total cases
        for qname, cases in q.items():
            pct = cases / total * 100
            if pct >= 50:
                seasonal_diseases.append((disease, qname, pct, total))

seasonal_diseases.sort(key=lambda x: -x[2])
for disease, qname, pct, total in seasonal_diseases:
    print('  %s: %.0f%% of %d cases in %s' % (disease, pct, total, qname))

# Monthly heatmap for top diseases
print('\n=== MONTHLY CASE DISTRIBUTION (Top 10 Diseases) ===')
months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']

disease_monthly = defaultdict(lambda: [0]*12)
for month_key, month_data in mt.items():
    year, month = month_key.split('-')
    month = int(month)
    if 'diseases' in month_data:
        for disease, cases in month_data['diseases'].items():
            disease_monthly[disease][month-1] += cases

top10 = sorted(disease_monthly.items(), key=lambda x: sum(x[1]), reverse=True)[:10]
print('\n%-20s %s' % ('Disease', '  '.join('%4s' % m for m in months)))
print('-' * 80)
for disease, monthly in top10:
    vals = '  '.join('%4d' % v for v in monthly)
    print('%-20s %s' % (disease[:19], vals))

# Peak month detection
print('\n=== PEAK MONTHS BY DISEASE ===')
for disease, monthly in top10:
    peak_idx = monthly.index(max(monthly))
    low_idx = monthly.index(min(monthly))
    ratio = max(monthly) / (min(monthly) + 1)
    print('  %s: Peak in %s, Low in %s (%.1fx variation)' % (
        disease, months[peak_idx], months[low_idx], ratio
    ))
