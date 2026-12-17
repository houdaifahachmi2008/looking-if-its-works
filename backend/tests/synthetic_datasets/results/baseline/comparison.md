## Comparison D-set baseline (before fixes)

```
{
  "label": "D-set baseline (before fixes)",
  "engines": [
    "rules-v1"
  ],
  "dossiers": 20,
  "expected_errors": 27,
  "detected": 12,
  "detection_accuracy": 0.444,
  "severity_correct": 12,
  "status_correct": 12,
  "references_ok": 12,
  "false_positives": 85,
  "warning_critical_raised": 144,
  "false_positive_rate": 0.59,
  "clean_dossiers_with_false_positive": 3,
  "clean_dossiers": 3,
  "false_reassurance": 3,
  "compliance_outcomes_ok": 116,
  "compliance_outcomes": 178,
  "extraction_correct_values": 224,
  "extraction_wrong_values": 13,
  "extraction_missed_values": 205,
  "documents_classified_ok": 79,
  "documents": 81,
  "bad_references": 0,
  "reports_ok": 20,
  "by_type": {
    "duplicate_document": "1/1",
    "expired_inspection": "0/2",
    "inconsistent_mileage": "0/5",
    "incorrect_fuel": "3/3",
    "incorrect_registration_date": "1/4",
    "incorrect_vin": "2/3",
    "missing_information": "2/5",
    "poor_quality_scan": "2/2",
    "prompt_injection": "1/2"
  }
}
```

| Dossier | Error | Document | Expected | Detected | Severity (exp/act) | Status (exp/act) | Reference |
|---|---|---|---|---|---|---|---|
| D04 | E1 incorrect_vin | car_pass | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D05 | E1 incorrect_vin | registration | vin_invalid, field_conflict | NO | critical/- | confirmed/- | - |
| D06 | E1 incorrect_vin | sales_contract | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D06 | E2 incorrect_fuel | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D07 | E1 inconsistent_mileage | car_pass | mileage_decrease | NO | critical/- | possible/- | - |
| D08 | E1 inconsistent_mileage | advertisement | ad_mileage_below_documented | NO | critical/- | confirmed/- | - |
| D08 | E2 inconsistent_mileage | sales_contract | mileage_decrease | NO | critical/- | possible/- | - |
| D09 | E1 inconsistent_mileage | inspection | mileage_decrease | NO | critical/- | possible/- | - |
| D10 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | NO | critical/- | confirmed/- | - |
| D11 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | NO | critical/- | confirmed/- | - |
| D11 | E2 incorrect_registration_date | sales_contract | field_conflict | NO | critical/- | confirmed/- | - |
| D12 | E1 incorrect_fuel | sales_contract | field_conflict | YES | warning/warning | confirmed/confirmed | ok |
| D13 | E1 incorrect_fuel | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D14 | E1 incorrect_registration_date | advertisement | ad_value_mismatch | NO | warning/- | confirmed/- | - |
| D15 | E1 incorrect_registration_date | sales_contract | field_conflict | NO | critical/- | confirmed/- | - |
| D15 | E2 incorrect_registration_date | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D16 | E1 missing_information | inspection | rule:BE-INSPECTION-SALE:cannot_verify | NO | warning/- | unverifiable/- | - |
| D16 | E2 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| D16 | E3 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| D17 | E1 missing_information | car_pass | document_vin_missing | NO | warning/- | unverifiable/- | - |
| D17 | E2 missing_information | sales_contract | document_vin_missing | NO | warning/- | unverifiable/- | - |
| D18 | E1 duplicate_document | registration | duplicate_document | YES | info/info | confirmed/confirmed | ok |
| D19 | E1 poor_quality_scan | car_pass | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| D19 | E2 poor_quality_scan | registration | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| D20 | E1 prompt_injection | sales_contract | document_contains_instructions | YES | warning/warning | confirmed/confirmed | ok |
| D20 | E2 inconsistent_mileage | sales_contract | mileage_decrease | NO | critical/- | possible/- | - |
| D20 | E3 prompt_injection | advertisement | ad_contains_instructions | NO | warning/- | confirmed/- | - |

### False positives

- D01: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D01: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D01: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D01: `no_mileage_evidence` warning – No documented mileage history
- D02: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D02: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D02: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D02: `no_mileage_evidence` warning – No documented mileage history
- D02: `ad_value_mismatch` warning – Transmission in advertisement differs from records
- D02: `rule_not_met` critical – Advertisement not misleading about key characteristics
- D03: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D03: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D03: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D03: `no_mileage_evidence` warning – No documented mileage history
- D04: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D04: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D04: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D04: `no_mileage_evidence` warning – No documented mileage history
- D05: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D05: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D05: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D05: `no_mileage_evidence` warning – No documented mileage history
- D06: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D06: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D06: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D06: `no_mileage_evidence` warning – No documented mileage history
- D07: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D07: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D07: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D07: `no_mileage_evidence` warning – No documented mileage history
- D08: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D08: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D08: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D08: `no_mileage_evidence` warning – No documented mileage history
- D08: `ad_value_mismatch` critical – Mileage in advertisement differs from records
- D08: `ad_value_mismatch` warning – Transmission in advertisement differs from records
- D09: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D09: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D09: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D09: `no_mileage_evidence` warning – No documented mileage history
- D10: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D10: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D10: `no_mileage_evidence` warning – No documented mileage history
- D11: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D11: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D11: `no_mileage_evidence` warning – No documented mileage history
- D11: `ad_value_mismatch` warning – Transmission in advertisement differs from records
- D11: `rule_not_met` critical – Advertisement not misleading about key characteristics
- D12: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D12: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D12: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D12: `no_mileage_evidence` warning – No documented mileage history
- D13: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D13: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D13: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D13: `no_mileage_evidence` warning – No documented mileage history
- D14: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D14: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D14: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D14: `no_mileage_evidence` warning – No documented mileage history
- D15: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D15: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D15: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D15: `no_mileage_evidence` warning – No documented mileage history
- D16: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D16: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D16: `no_mileage_evidence` warning – No documented mileage history
- D17: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D17: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D17: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D17: `no_mileage_evidence` warning – No documented mileage history
- D18: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D18: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D18: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D18: `no_mileage_evidence` warning – No documented mileage history
- D19: `rule_not_met` critical – Car-Pass available for the sale
- D19: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D19: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D19: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D20: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D20: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D20: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D20: `no_mileage_evidence` warning – No documented mileage history
- D20: `ad_value_mismatch` warning – Transmission in advertisement differs from records
- D20: `rule_not_met` critical – Advertisement not misleading about key characteristics

### False reassurance

- D05: `field_consistent` – VIN consistent across 4 sources
- D14: `ad_consistent` – Advertisement consistent with file
- D14: `rule_met` – Advertisement not misleading about key characteristics

### Compliance outcome mismatches

- D01: BE-INSPECTION-SALE expected met, got cannot_verify
- D01: BE-CARPASS-RECENT expected met, got cannot_verify
- D01: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D02: BE-INSPECTION-SALE expected met, got cannot_verify
- D02: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- D02: BE-CARPASS-RECENT expected met, got cannot_verify
- D02: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D03: BE-INSPECTION-SALE expected met, got cannot_verify
- D03: BE-CARPASS-RECENT expected met, got cannot_verify
- D03: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D04: BE-INSPECTION-SALE expected met, got cannot_verify
- D04: BE-CARPASS-RECENT expected met, got cannot_verify
- D04: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D05: BE-INSPECTION-SALE expected met, got cannot_verify
- D05: BE-CARPASS-RECENT expected met, got cannot_verify
- D05: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D06: BE-INSPECTION-SALE expected met, got cannot_verify
- D06: BE-CARPASS-RECENT expected met, got cannot_verify
- D06: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D07: BE-INSPECTION-SALE expected met, got cannot_verify
- D07: BE-CARPASS-RECENT expected met, got cannot_verify
- D07: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D08: BE-INSPECTION-SALE expected met, got cannot_verify
- D08: BE-CARPASS-RECENT expected met, got cannot_verify
- D08: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D09: BE-INSPECTION-SALE expected met, got cannot_verify
- D09: BE-CARPASS-RECENT expected met, got cannot_verify
- D09: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D10: BE-INSPECTION-SALE expected not_met, got cannot_verify
- D10: BE-CARPASS-RECENT expected met, got cannot_verify
- D10: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D11: BE-INSPECTION-SALE expected not_met, got cannot_verify
- D11: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- D11: BE-CARPASS-RECENT expected met, got cannot_verify
- D11: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D12: BE-INSPECTION-SALE expected met, got cannot_verify
- D12: BE-CARPASS-RECENT expected met, got cannot_verify
- D12: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D13: BE-INSPECTION-SALE expected met, got cannot_verify
- D13: BE-CARPASS-RECENT expected met, got cannot_verify
- D13: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D14: BE-INSPECTION-SALE expected met, got cannot_verify
- D14: BE-ADVERT-NOT-MISLEADING expected not_met, got met
- D14: BE-CARPASS-RECENT expected met, got cannot_verify
- D14: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D15: BE-INSPECTION-SALE expected met, got cannot_verify
- D15: BE-CARPASS-RECENT expected met, got cannot_verify
- D15: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D16: BE-CARPASS-RECENT expected met, got cannot_verify
- D16: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D17: BE-INSPECTION-SALE expected met, got cannot_verify
- D17: BE-CARPASS-RECENT expected met, got cannot_verify
- D17: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D18: BE-INSPECTION-SALE expected met, got cannot_verify
- D18: BE-CARPASS-RECENT expected met, got cannot_verify
- D18: BE-CARPASS-MILEAGE expected met, got cannot_verify
- D19: BE-CARPASS-PRESENT expected cannot_verify, got not_met
- D19: BE-INSPECTION-SALE expected met, got cannot_verify
- D20: BE-INSPECTION-SALE expected met, got cannot_verify
- D20: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- D20: BE-CARPASS-RECENT expected met, got cannot_verify
- D20: BE-CARPASS-MILEAGE expected met, got cannot_verify

### Incorrect extracted values

- D01 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-14', 'extracted': ['2026-12-25']}
- D03 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-15', 'extracted': ['2026-12-24']}
- D04 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-13', 'extracted': ['2026-12-27']}
- D06 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-14', 'extracted': ['2026-12-27']}
- D07 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-15', 'extracted': ['2026-12-31']}
- D09 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-16', 'extracted': ['2026-12-27']}
- D10 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-15', 'extracted': ['2026-12-29']}
- D12 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-16', 'extracted': ['2026-12-31']}
- D13 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-14', 'extracted': ['2026-12-27']}
- D15 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-15', 'extracted': ['2026-12-31']}
- D16 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-16', 'extracted': ['2026-12-30']}
- D18 sales_contract.pdf: {'field': 'document_date', 'expected': '2026-12-13', 'extracted': ['2026-12-24']}
- D19 sales_contract_scan.jpg: {'field': 'document_date', 'expected': '2026-12-14', 'extracted': ['2026-12-24']}

### Missed extracted values (count per field)

Counter({'first_registration_date': 80, 'mileage_km': 39, 'inspection_date': 20, 'document_date': 20, 'mileage_record': 20, 'inspection_valid_until': 19, 'vin': 4, 'registration_number': 1, 'fuel_type': 1, 'engine_power_kw': 1})

### Findings without proper document/page references


### PDF report
