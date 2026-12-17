"""Draft sales-agreement templates. They contain ONLY factual data sections (parties, vehicle, price, delivery,
documents, warranty as entered by the dealer). No legal clauses are inserted. All templates are
`pending_legal_review` and must be reviewed by a qualified Belgian legal professional before commercial use.
Syntax: {{placeholder}}; lines starting with '# ' are section headings."""

TEMPLATES = [
    {"name": "Verkoopovereenkomst tweedehandsvoertuig", "language": "nl", "body": """# Verkoopovereenkomst tweedehandsvoertuig
Overeenkomst nr. {{contract_number}} – opgemaakt op {{contract_date}}
# 1. Partijen
Verkoper: {{seller_name}}, {{seller_address}}. Ondernemingsnummer: {{seller_enterprise_number}}. Btw: {{seller_vat_number}}.
Koper: {{buyer_name}}, {{buyer_address}}. E-mail: {{buyer_email}}. Telefoon: {{buyer_phone}}. Koper handelt als: {{buyer_type}}.
# 2. Voertuig
Merk/model: {{brand}} {{model}} {{version}}
Chassisnummer (VIN): {{vin}}
Nummerplaat: {{registration_number}}
Eerste inschrijving: {{first_registration_date}}
Kilometerstand bij verkoop: {{mileage_km}} km
Brandstof: {{fuel_type}} – Transmissie: {{transmission}}
# 3. Prijs en betaling
Totale verkoopprijs (btw inbegrepen): EUR {{price}}
Voorschot: EUR {{deposit}}
Betalingswijze: {{payment_method}}
# 4. Levering
Leveringsdatum: {{delivery_date}} – Plaats: {{delivery_place}}
# 5. Overhandigde documenten
{{documents_handed_over}}
# 6. Garantie
Garantieduur: {{warranty_months}} maanden. {{warranty_terms}}
# 7. Bijzondere afspraken
{{special_conditions}}
# Handtekeningen
Verkoper: ______________________          Koper: ______________________"""},
    {"name": "Contrat de vente de véhicule d'occasion", "language": "fr", "body": """# Contrat de vente de véhicule d'occasion
Contrat n° {{contract_number}} – établi le {{contract_date}}
# 1. Parties
Vendeur : {{seller_name}}, {{seller_address}}. Numéro d'entreprise : {{seller_enterprise_number}}. TVA : {{seller_vat_number}}.
Acheteur : {{buyer_name}}, {{buyer_address}}. E-mail : {{buyer_email}}. Téléphone : {{buyer_phone}}. L'acheteur agit en tant que : {{buyer_type}}.
# 2. Véhicule
Marque/modèle : {{brand}} {{model}} {{version}}
Numéro de châssis (VIN) : {{vin}}
Plaque d'immatriculation : {{registration_number}}
Première immatriculation : {{first_registration_date}}
Kilométrage à la vente : {{mileage_km}} km
Carburant : {{fuel_type}} – Transmission : {{transmission}}
# 3. Prix et paiement
Prix de vente total (TVA comprise) : EUR {{price}}
Acompte : EUR {{deposit}}
Mode de paiement : {{payment_method}}
# 4. Livraison
Date de livraison : {{delivery_date}} – Lieu : {{delivery_place}}
# 5. Documents remis
{{documents_handed_over}}
# 6. Garantie
Durée de la garantie : {{warranty_months}} mois. {{warranty_terms}}
# 7. Conditions particulières
{{special_conditions}}
# Signatures
Vendeur : ______________________          Acheteur : ______________________"""},
    {"name": "Used vehicle sales agreement", "language": "en", "body": """# Used vehicle sales agreement
Agreement no. {{contract_number}} – drawn up on {{contract_date}}
# 1. Parties
Seller: {{seller_name}}, {{seller_address}}. Enterprise number: {{seller_enterprise_number}}. VAT: {{seller_vat_number}}.
Buyer: {{buyer_name}}, {{buyer_address}}. E-mail: {{buyer_email}}. Phone: {{buyer_phone}}. Buyer acts as: {{buyer_type}}.
# 2. Vehicle
Make/model: {{brand}} {{model}} {{version}}
Chassis number (VIN): {{vin}}
Registration number: {{registration_number}}
First registration: {{first_registration_date}}
Mileage at sale: {{mileage_km}} km
Fuel: {{fuel_type}} – Transmission: {{transmission}}
# 3. Price and payment
Total sale price (VAT included): EUR {{price}}
Deposit: EUR {{deposit}}
Payment method: {{payment_method}}
# 4. Delivery
Delivery date: {{delivery_date}} – Place: {{delivery_place}}
# 5. Documents handed over
{{documents_handed_over}}
# 6. Warranty
Warranty period: {{warranty_months}} months. {{warranty_terms}}
# 7. Special conditions
{{special_conditions}}
# Signatures
Seller: ______________________          Buyer: ______________________"""},
]
