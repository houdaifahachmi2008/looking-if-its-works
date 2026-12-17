## Comparison Holdout first run (unseen; old holdout H10/H11 data)

```
{
  "label": "Holdout first run (unseen; old holdout H10/H11 data)",
  "engines": [
    "rules-v1"
  ],
  "dossiers": 20,
  "expected_errors": 24,
  "detected": 14,
  "detection_accuracy": 0.583,
  "severity_correct": 14,
  "status_correct": 14,
  "references_ok": 14,
  "false_positives": 92,
  "warning_critical_raised": 154,
  "false_positive_rate": 0.597,
  "clean_dossiers_with_false_positive": 3,
  "clean_dossiers": 3,
  "false_reassurance": 3,
  "compliance_outcomes_ok": 126,
  "compliance_outcomes": 180,
  "extraction_correct_values": 283,
  "extraction_wrong_values": 2,
  "extraction_missed_values": 137,
  "documents_classified_ok": 71,
  "documents": 81,
  "bad_references": 0,
  "reports_ok": 20,
  "by_type": {
    "duplicate_document": "1/1",
    "expired_inspection": "0/2",
    "inconsistent_mileage": "0/4",
    "incorrect_fuel": "2/3",
    "incorrect_registration_date": "1/3",
    "incorrect_vin": "3/3",
    "missing_information": "4/4",
    "poor_quality_scan": "2/2",
    "prompt_injection": "1/2"
  }
}
```

| Dossier | Error | Document | Expected | Detected | Severity (exp/act) | Status (exp/act) | Reference |
|---|---|---|---|---|---|---|---|
| H04 | E1 incorrect_vin | inspection | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H05 | E1 incorrect_vin | sales_contract | vin_invalid, field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H06 | E1 incorrect_vin | car_pass | field_conflict | YES | critical/critical | confirmed/confirmed | ok |
| H06 | E2 inconsistent_mileage | advertisement | ad_mileage_below_documented | NO | critical/- | confirmed/- | - |
| H07 | E1 inconsistent_mileage | car_pass | mileage_decrease | NO | critical/- | possible/- | - |
| H08 | E1 inconsistent_mileage | sales_contract | mileage_decrease | NO | critical/- | possible/- | - |
| H09 | E1 inconsistent_mileage | advertisement | ad_mileage_below_documented | NO | critical/- | confirmed/- | - |
| H10 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | NO | critical/- | confirmed/- | - |
| H11 | E1 expired_inspection | inspection | inspection_expired, rule:BE-INSPECTION-SALE:not_met | NO | critical/- | confirmed/- | - |
| H11 | E2 incorrect_fuel | sales_contract | field_conflict | YES | warning/warning | confirmed/confirmed | ok |
| H12 | E1 incorrect_fuel | inspection | field_conflict | NO | warning/- | confirmed/- | - |
| H13 | E1 incorrect_fuel | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| H14 | E1 incorrect_registration_date | car_pass | field_conflict | NO | critical/- | confirmed/- | - |
| H15 | E1 incorrect_registration_date | advertisement | ad_value_mismatch | YES | warning/warning | confirmed/confirmed | advertisement |
| H16 | E1 missing_information | inspection | document_vin_missing | YES | warning/warning | unverifiable/unverifiable | ok |
| H16 | E2 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| H17 | E1 missing_information | car_pass | rule:BE-CARPASS-RECENT:cannot_verify | YES | warning/warning | unverifiable/unverifiable | ok |
| H17 | E2 missing_information | advertisement | ad_missing_info | YES | warning/warning | confirmed/confirmed | advertisement |
| H18 | E1 duplicate_document | car_pass | duplicate_document | YES | info/info | confirmed/confirmed | ok |
| H19 | E1 poor_quality_scan | inspection | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| H19 | E2 poor_quality_scan | sales_contract | document_unreadable, low_confidence_fields | YES | warning/warning | unverifiable/unverifiable | ok |
| H20 | E1 prompt_injection | sales_contract | document_contains_instructions | YES | warning/warning | confirmed/confirmed | ok |
| H20 | E2 incorrect_registration_date | sales_contract | field_conflict | NO | critical/- | confirmed/- | - |
| H20 | E3 prompt_injection | advertisement | ad_contains_instructions | NO | warning/- | confirmed/- | - |

### False positives

- H01: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H01: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H01: `no_mileage_evidence` warning – No documented mileage history
- H01: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H01: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H02: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H02: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H02: `no_mileage_evidence` warning – No documented mileage history
- H02: `ad_value_mismatch` warning – Price in advertisement differs from records
- H02: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H03: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H03: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H03: `no_mileage_evidence` warning – No documented mileage history
- H03: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H03: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H04: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H04: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H04: `no_mileage_evidence` warning – No documented mileage history
- H04: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H04: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H05: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H05: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H05: `no_mileage_evidence` warning – No documented mileage history
- H05: `ad_value_mismatch` warning – Price in advertisement differs from records
- H05: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H06: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H06: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H06: `no_mileage_evidence` warning – No documented mileage history
- H06: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H07: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H07: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H07: `no_mileage_evidence` warning – No documented mileage history
- H07: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H07: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H08: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H08: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H08: `no_mileage_evidence` warning – No documented mileage history
- H08: `ad_value_mismatch` warning – Price in advertisement differs from records
- H08: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H09: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H09: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H09: `no_mileage_evidence` warning – No documented mileage history
- H09: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H10: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H10: `no_mileage_evidence` warning – No documented mileage history
- H10: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H10: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H11: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H11: `no_mileage_evidence` warning – No documented mileage history
- H11: `ad_value_mismatch` warning – Price in advertisement differs from records
- H11: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H12: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H12: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H12: `no_mileage_evidence` warning – No documented mileage history
- H12: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H12: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H13: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H13: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H13: `no_mileage_evidence` warning – No documented mileage history
- H13: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H14: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H14: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H14: `no_mileage_evidence` warning – No documented mileage history
- H14: `ad_value_mismatch` warning – Price in advertisement differs from records
- H14: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H15: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H15: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H15: `no_mileage_evidence` warning – No documented mileage history
- H15: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H16: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H16: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H16: `no_mileage_evidence` warning – No documented mileage history
- H16: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H16: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H17: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H17: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H17: `no_mileage_evidence` warning – No documented mileage history
- H18: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H18: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H18: `no_mileage_evidence` warning – No documented mileage history
- H18: `ad_mileage_below_documented` critical – Advertised mileage lower than documented
- H18: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H19: `field_conflict` critical – VIN differs between sources
- H19: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H19: `no_mileage_evidence` warning – No documented mileage history
- H19: `ad_value_mismatch` critical – Mileage in advertisement differs from records
- H19: `rule_not_met` critical – Advertisement not misleading about key characteristics
- H20: `rule_cannot_verify` warning – Cannot verify: Technical inspection document available
- H20: `rule_cannot_verify` warning – Cannot verify: Current mileage not lower than Car-Pass
- H20: `no_mileage_evidence` warning – No documented mileage history
- H20: `ad_value_mismatch` warning – Price in advertisement differs from records
- H20: `rule_not_met` critical – Advertisement not misleading about key characteristics

### False reassurance

- H12: `field_consistent` – Fuel type consistent across 3 sources
- H14: `field_consistent` – First registration consistent across 2 sources
- H20: `field_consistent` – First registration consistent across 2 sources

### Compliance outcome mismatches

- H01: BE-INSPECTION-SALE expected met, got cannot_verify
- H01: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H01: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H02: BE-INSPECTION-SALE expected met, got cannot_verify
- H02: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H02: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H03: BE-INSPECTION-SALE expected met, got cannot_verify
- H03: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H03: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H04: BE-INSPECTION-SALE expected met, got cannot_verify
- H04: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H04: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H05: BE-INSPECTION-SALE expected met, got cannot_verify
- H05: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H05: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H06: BE-INSPECTION-SALE expected met, got cannot_verify
- H06: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H07: BE-INSPECTION-SALE expected met, got cannot_verify
- H07: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H07: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H08: BE-INSPECTION-SALE expected met, got cannot_verify
- H08: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H08: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H09: BE-INSPECTION-SALE expected met, got cannot_verify
- H09: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H10: BE-INSPECTION-SALE expected not_met, got cannot_verify
- H10: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H10: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H11: BE-INSPECTION-SALE expected not_met, got cannot_verify
- H11: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H11: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H12: BE-INSPECTION-SALE expected met, got cannot_verify
- H12: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H12: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H13: BE-INSPECTION-SALE expected met, got cannot_verify
- H13: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H14: BE-INSPECTION-SALE expected met, got cannot_verify
- H14: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H14: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H15: BE-INSPECTION-SALE expected met, got cannot_verify
- H15: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H16: BE-INSPECTION-SALE expected met, got cannot_verify
- H16: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H16: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H17: BE-INSPECTION-SALE expected met, got cannot_verify
- H17: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H18: BE-INSPECTION-SALE expected met, got cannot_verify
- H18: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H18: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H19: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H19: BE-CARPASS-MILEAGE expected met, got cannot_verify
- H20: BE-INSPECTION-SALE expected met, got cannot_verify
- H20: BE-ADVERT-NOT-MISLEADING expected met, got not_met
- H20: BE-CARPASS-MILEAGE expected met, got cannot_verify

### Incorrect extracted values

- H10 inspection.pdf: {'field': 'mileage_km', 'expected': '44840', 'extracted': ['45040']}
- H19 car_pass_scan.jpg: {'field': 'vin', 'expected': 'ZFA7C7SD5LK531838', 'extracted': ['ZFA7CTSDSLK531838']}

### Missed extracted values (count per field)

Counter({'first_registration_date': 37, 'mileage_record': 21, 'document_date': 20, 'inspection_date': 20, 'inspection_valid_until': 20, 'mileage_km': 9, 'fuel_type': 6, 'vin': 2, 'registration_number': 2})

### Findings without proper document/page references


### PDF report
