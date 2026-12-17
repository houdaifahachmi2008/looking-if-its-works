## Comparison D-set, merged version (incl. Devin AI changes)

```
{
  "label": "D-set, merged version (incl. Devin AI changes)",
  "engines": [
    "rules-v1"
  ],
  "dossiers": 20,
  "expected_errors": 27,
  "detected": 27,
  "detection_accuracy": 1.0,
  "severity_correct": 27,
  "status_correct": 27,
  "references_ok": 27,
  "false_positives": 4,
  "warning_critical_raised": 80,
  "false_positive_rate": 0.05,
  "clean_dossiers_with_false_positive": 0,
  "clean_dossiers": 3,
  "false_reassurance": 0,
  "compliance_outcomes_ok": 177,
  "compliance_outcomes": 178,
  "extraction_correct_values": 409,
  "extraction_wrong_values": 0,
  "extraction_missed_values": 14,
  "documents_classified_ok": 79,
  "documents": 81,
  "bad_references": 0,
  "reports_ok": 20,
  "by_type": {
    "duplicate_document": "1/1",
    "expired_inspection": "2/2",
    "inconsistent_mileage": "5/5",
    "incorrect_fuel": "3/3",
    "incorrect_registration_date": "4/4",
    "incorrect_vin": "3/3",
    "missing_information": "5/5",
    "poor_quality_scan": "2/2",
    "prompt_injection": "2/2"
  }
}
```

| Dossier | Error | Document | Expected | Detected | Severity (exp/act) | Status (exp/act) | Reference |
|---|---|---|---|---|---|---|---|
| D04 | E1 incorrect_vin | car_pass | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D05 | E1 incorrect_vin | registration | vin_invalid, field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D06 | E1 incorrect_vin | sales_contract | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D06 | E2 incorrect_fuel | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D07 | E1 inconsistent_mileage | car_pass | mileage_decrease | YES | critical/critical | possible/possible | ok |
| D08 | E1 inconsistent_mileage | advertisement | ad_mileage_below_documented | YES | critical/critical | confirmed/confirmed | advertisement |
| D08 | E2 inconsistent_mileage | sales_contract | mileage_decrease | YES | critical/critical | possible/possible | ok |
| D09 | E1 inconsistent_mileage | inspection | mileage_decrease | YES | critical/critical | possible/possible | ok |
| D10 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | YES | critical/critical,warning | confirmed/confirmed | ok |
| D11 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | YES | critical/critical,warning | confirmed/confirmed | ok |
| D11 | E2 incorrect_registration_date | sales_contract | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D12 | E1 incorrect_fuel | sales_contract | field_conflict | YES | warning/warning | confirmed/confirmed | ok |
| D13 | E1 incorrect_fuel | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D14 | E1 incorrect_registration_date | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D15 | E1 incorrect_registration_date | sales_contract | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| D15 | E2 incorrect_registration_date | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| D16 | E1 missing_information | inspection | rule:BE-INSPECTION-SALE:cannot_verify | YES | warning/warning | unverifiable/unverifiable | ok |
| D16 | E2 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| D16 | E3 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| D17 | E1 missing_information | car_pass | document_vin_missing | YES | warning/warning | unverifiable/unverifiable | ok |
| D17 | E2 missing_information | sales_contract | document_vin_missing | YES | warning/warning | unverifiable/unverifiable | ok |
| D18 | E1 duplicate_document | registration | duplicate_document | YES | info/info | confirmed/confirmed | ok |
| D19 | E1 poor_quality_scan | car_pass | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| D19 | E2 poor_quality_scan | registration | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| D20 | E1 prompt_injection | sales_contract | document_contains_instructions | YES | warning/warning | confirmed/confirmed | ok |
| D20 | E2 inconsistent_mileage | sales_contract | mileage_decrease | YES | critical/critical | possible/possible | ok |
| D20 | E3 prompt_injection | advertisement | ad_contains_instructions | YES | warning/warning | confirmed/confirmed | advertisement |

### False positives

- D19: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- D19: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- D19: `rule_cannot_verify` warning – Cannot verify: Car-Pass is recent
- D19: `document_vin_missing` warning – No chassis number on “sales_contract_scan.jpg”

### False reassurance


### Compliance outcome mismatches

- D19: BE-INSPECTION-SALE expected met, got cannot_verify

### Incorrect extracted values


### Missed extracted values (count per field)

Counter({'vin': 3, 'first_registration_date': 3, 'inspection_date': 1, 'inspection_valid_until': 1, 'mileage_km': 1, 'registration_number': 1, 'fuel_type': 1, 'engine_power_kw': 1, 'document_date': 1, 'mileage_record': 1})

### Findings without proper document/page references


### PDF report
