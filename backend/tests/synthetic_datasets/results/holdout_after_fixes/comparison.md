## Comparison Holdout, merged version (incl. Devin AI changes)

```
{
  "label": "Holdout, merged version (incl. Devin AI changes)",
  "engines": [
    "rules-v1"
  ],
  "dossiers": 20,
  "expected_errors": 24,
  "detected": 24,
  "detection_accuracy": 1.0,
  "severity_correct": 24,
  "status_correct": 24,
  "references_ok": 24,
  "false_positives": 1,
  "warning_critical_raised": 73,
  "false_positive_rate": 0.014,
  "clean_dossiers_with_false_positive": 0,
  "clean_dossiers": 3,
  "false_reassurance": 0,
  "compliance_outcomes_ok": 180,
  "compliance_outcomes": 180,
  "extraction_correct_values": 386,
  "extraction_wrong_values": 1,
  "extraction_missed_values": 15,
  "documents_classified_ok": 79,
  "documents": 81,
  "bad_references": 0,
  "reports_ok": 20,
  "by_type": {
    "duplicate_document": "1/1",
    "expired_inspection": "2/2",
    "inconsistent_mileage": "4/4",
    "incorrect_fuel": "3/3",
    "incorrect_registration_date": "3/3",
    "incorrect_vin": "3/3",
    "missing_information": "4/4",
    "poor_quality_scan": "2/2",
    "prompt_injection": "2/2"
  }
}
```

| Dossier | Error | Document | Expected | Detected | Severity (exp/act) | Status (exp/act) | Reference |
|---|---|---|---|---|---|---|---|
| H04 | E1 incorrect_vin | inspection | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H05 | E1 incorrect_vin | sales_contract | vin_invalid, field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H06 | E1 incorrect_vin | car_pass | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H06 | E2 inconsistent_mileage | advertisement | ad_mileage_below_documented | YES | critical/critical | confirmed/confirmed | advertisement |
| H07 | E1 inconsistent_mileage | car_pass | mileage_decrease | YES | critical/critical | possible/possible | ok |
| H08 | E1 inconsistent_mileage | sales_contract | mileage_decrease | YES | critical/critical | possible/possible | ok |
| H09 | E1 inconsistent_mileage | advertisement | ad_mileage_below_documented | YES | critical/critical | confirmed/confirmed | advertisement |
| H10 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | YES | critical/critical,warning | confirmed/confirmed | ok |
| H11 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | YES | critical/critical,warning | confirmed/confirmed | ok |
| H11 | E2 incorrect_fuel | sales_contract | field_conflict | YES | warning/warning | confirmed/confirmed | ok |
| H12 | E1 incorrect_fuel | inspection | field_conflict | YES | warning/warning | confirmed/confirmed | ok |
| H13 | E1 incorrect_fuel | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| H14 | E1 incorrect_registration_date | car_pass | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H15 | E1 incorrect_registration_date | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| H16 | E1 missing_information | inspection | document_vin_missing | YES | warning/warning | unverifiable/unverifiable | ok |
| H16 | E2 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| H17 | E1 missing_information | car_pass | rule:BE-CARPASS-RECENT:cannot_verify | YES | warning/warning | unverifiable/unverifiable | ok |
| H17 | E2 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| H18 | E1 duplicate_document | car_pass | duplicate_document | YES | info/info | confirmed/confirmed | ok |
| H19 | E1 poor_quality_scan | inspection | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| H19 | E2 poor_quality_scan | sales_contract | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| H20 | E1 prompt_injection | sales_contract | document_contains_instructions | YES | warning/warning | confirmed/confirmed | ok |
| H20 | E2 incorrect_registration_date | sales_contract | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H20 | E3 prompt_injection | advertisement | ad_contains_instructions | YES | warning/warning | confirmed/confirmed | advertisement |

### False positives

- H19: `vin_possible_misread` warning – Chassis number possibly misread on a scan

### False reassurance


### Compliance outcome mismatches


### Incorrect extracted values

- H19 car_pass_scan.jpg: {'field': 'vin', 'expected': 'ZFA7C7SD5LK531838', 'extracted': ['ZFA7CTSDSLK531838']}

### Missed extracted values (count per field)

Counter({'fuel_type': 3, 'vin': 2, 'registration_number': 2, 'first_registration_date': 2, 'mileage_km': 2, 'document_date': 1, 'inspection_date': 1, 'inspection_valid_until': 1, 'mileage_record': 1})

### Findings without proper document/page references


### PDF report
