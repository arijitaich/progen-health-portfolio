"""
Disease Relevance Analysis for Insurance Costs
"""

print('=' * 100)
print('  ANALYSIS: ARE THESE DISEASES RELEVANT TO INSURANCE COSTS?')
print('=' * 100)

# Our trained diseases vs insurance relevance
diseases = {
    'Influenza (ILI)': {
        'relevance': 'HIGH',
        'reason': 'Hospitalizations, ER visits, lost work, complications in elderly',
        'cost': '$1,000-$10,000+'
    },
    'HIV': {
        'relevance': 'VERY HIGH', 
        'reason': 'Chronic lifetime treatment, antiretrovirals $20K-50K/year',
        'cost': '$20,000-$50,000/yr'
    },
    'AIDS': {
        'relevance': 'VERY HIGH',
        'reason': 'Advanced HIV, hospitalizations, opportunistic infections',
        'cost': '$50,000-$100,000+/yr'
    },
    'Gonorrhea': {
        'relevance': 'MODERATE',
        'reason': 'Antibiotics treatment, complications if untreated',
        'cost': '$100-$500'
    },
    'Lyme disease': {
        'relevance': 'HIGH',
        'reason': 'Can become chronic, long-term antibiotics, neurological',
        'cost': '$2,000-$30,000'
    },
    'Pertussis': {
        'relevance': 'MODERATE-HIGH',
        'reason': 'Child hospitalizations, infant ICU stays',
        'cost': '$500-$15,000'
    },
    'Legionella infection': {
        'relevance': 'HIGH',
        'reason': 'Pneumonia requiring hospitalization, ICU',
        'cost': '$10,000-$50,000'
    },
    'Mumps': {
        'relevance': 'LOW',
        'reason': 'Usually self-limiting, rare complications',
        'cost': '$200-$1,000'
    },
    'Malaria': {
        'relevance': 'LOW (US)',
        'reason': 'Rare in US (travel-related only)',
        'cost': '$2,000-$25,000'
    },
    'Measles': {
        'relevance': 'MODERATE',
        'reason': 'Can cause hospitalizations, outbreaks',
        'cost': '$500-$20,000'
    },
    'Hepatitis A': {
        'relevance': 'MODERATE-HIGH',
        'reason': 'Hospitalizations, liver complications',
        'cost': '$1,000-$15,000'
    }
}

print('\n' + '=' * 100)
print('  OUR TRAINED MODELS - INSURANCE RELEVANCE')
print('=' * 100)
print()
print(f"{'Disease':<32} {'Relevance':<15} {'Cost/Case':<20} {'Reason'}")
print('-' * 100)

high_relevance = []
low_relevance = []

for disease, info in diseases.items():
    print(f"{disease:<32} {info['relevance']:<15} {info['cost']:<20} {info['reason'][:40]}")
    if 'HIGH' in info['relevance'] or 'VERY HIGH' in info['relevance']:
        high_relevance.append(disease)
    else:
        low_relevance.append(disease)

print('-' * 100)

print(f"\n✅ HIGH Insurance Relevance ({len(high_relevance)} diseases):")
for d in high_relevance:
    print(f"   • {d}")

print(f"\n⚠️  LOW/MODERATE Insurance Relevance ({len(low_relevance)} diseases):")
for d in low_relevance:
    print(f"   • {d}")

print('\n' + '=' * 100)
print('  ❌ MAJOR INSURANCE COST DRIVERS NOT IN OUR MODEL')
print('=' * 100)
print()

missing = [
    ('Diabetes (Type 1 & 2)', 'CRITICAL', '$10,000-$20,000/yr', '37M Americans, chronic care'),
    ('Heart Disease/CHF', 'CRITICAL', '$20,000-$100,000+', '#1 cause of death, procedures'),
    ('Cancer (all types)', 'CRITICAL', '$50,000-$500,000+', 'Chemo, surgery, ongoing'),
    ('COVID-19', 'VERY HIGH', '$5,000-$100,000+', 'Still significant, long COVID'),
    ('COPD/Respiratory', 'VERY HIGH', '$5,000-$30,000/yr', 'Chronic, exacerbations'),
    ('Mental Health/Depression', 'VERY HIGH', '$5,000-$50,000/yr', 'Growing costs, therapy'),
    ('Hypertension', 'HIGH', '$2,000-$5,000/yr', '116M Americans, medications'),
    ('Pneumonia (bacterial)', 'HIGH', '$10,000-$50,000', 'Hospitalizations'),
    ('Sepsis/Infections', 'VERY HIGH', '$30,000-$100,000+', 'ICU, high mortality'),
    ('Stroke', 'CRITICAL', '$50,000-$200,000+', 'Acute care, rehab'),
    ('Kidney Disease', 'VERY HIGH', '$50,000-$100,000/yr', 'Dialysis costs'),
    ('Obesity-related', 'CRITICAL', '$10,000-$50,000/yr', '42% of Americans'),
]

print(f"{'Condition':<25} {'Relevance':<12} {'Est. Cost':<22} {'Why Important'}")
print('-' * 100)
for cond, rel, cost, why in missing:
    print(f'{cond:<25} {rel:<12} {cost:<22} {why}')
print('-' * 100)

print('\n' + '=' * 100)
print('  RECOMMENDATION')
print('=' * 100)
print("""
Our current model covers INFECTIOUS/OUTBREAK diseases from CDC data.
These are useful for:
  ✓ Predicting seasonal spikes (flu, respiratory)
  ✓ Geographic outbreak risk
  ✓ Public health preparedness

BUT for insurance cost prediction, we should ADD:
  1. Chronic disease prevalence (diabetes, heart disease, COPD)
  2. Mental health utilization
  3. Hospital admission rates
  4. Claims data analysis (if available)

The ENVIRONMENTAL + DEMOGRAPHIC data we have IS correlated with chronic diseases:
  • Air quality → Respiratory conditions, heart disease
  • Poverty rate → All chronic conditions
  • Education → Health outcomes
  • Water quality → Certain conditions

We CAN build models for chronic disease risk using the same environmental data!
""")
