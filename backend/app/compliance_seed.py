"""Initial Belgian rule set.

IMPORTANT: these rules were compiled from public Belgian legal sources for an MVP and are all marked
`pending_legal_review`. They must be checked by a qualified Belgian legal professional before commercial
use. Platform admins can edit them (each change creates a new version)."""
from datetime import date

EJUSTICE = "https://www.ejustice.just.fgov.be"

RULES = [
    {
        "code": "BE-CARPASS-PRESENT", "category": "car_pass", "applies_to": "vehicle_file", "check_type": "document_present",
        "params": {"doc_type": "car_pass"}, "severity": "critical",
        "title": {"en": "Car-Pass available for the sale", "nl": "Car-Pass beschikbaar voor de verkoop", "fr": "Car-Pass disponible pour la vente"},
        "description": {
            "en": "For the sale of a used vehicle in Belgium, the seller must hand over a Car-Pass to the buyer. No Car-Pass was found in the vehicle file.",
            "nl": "Bij de verkoop van een tweedehandsvoertuig in België moet de verkoper een Car-Pass aan de koper overhandigen. Er werd geen Car-Pass gevonden in het dossier.",
            "fr": "Lors de la vente d'un véhicule d'occasion en Belgique, le vendeur doit remettre un Car-Pass à l'acheteur. Aucun Car-Pass n'a été trouvé dans le dossier."},
        "legal_source": "Wet van 11 juni 2004 tot beteugeling van de fraude met de kilometerstand van voertuigen / Loi du 11 juin 2004 réprimant la fraude relative au kilométrage des véhicules; KB/AR 26 augustus/août 2006",
        "source_url": "https://www.car-pass.be", "effective_date": date(2006, 12, 1),
    },
    {
        "code": "BE-CARPASS-RECENT", "category": "car_pass", "applies_to": "vehicle_file", "check_type": "document_recent",
        "params": {"doc_type": "car_pass", "max_age_days": 60}, "severity": "warning",
        "title": {"en": "Car-Pass is recent", "nl": "Car-Pass is recent", "fr": "Car-Pass récent"},
        "description": {
            "en": "The Car-Pass handed over at sale should be recent (maximum age configured in this rule). The Car-Pass in the file is older or its date could not be read.",
            "nl": "De Car-Pass die bij de verkoop overhandigd wordt, moet recent zijn (maximale ouderdom ingesteld in deze regel). De Car-Pass in het dossier is ouder of de datum kon niet gelezen worden.",
            "fr": "Le Car-Pass remis lors de la vente doit être récent (ancienneté maximale définie dans cette règle). Le Car-Pass du dossier est plus ancien ou sa date n'a pas pu être lue."},
        "legal_source": "KB/AR 26 augustus/août 2006 betreffende de Car-Pass (uitvoering Wet 11 juni 2004) – maximum validity to be confirmed by legal review",
        "source_url": "https://www.car-pass.be", "effective_date": date(2006, 12, 1),
    },
    {
        "code": "BE-CARPASS-MILEAGE", "category": "car_pass", "applies_to": "vehicle_file", "check_type": "carpass_mileage_not_above_current",
        "params": {}, "severity": "critical",
        "title": {"en": "Current mileage not lower than Car-Pass", "nl": "Huidige kilometerstand niet lager dan Car-Pass", "fr": "Kilométrage actuel non inférieur au Car-Pass"},
        "description": {
            "en": "The mileage stated for the sale must not be lower than the last reading recorded on the Car-Pass.",
            "nl": "De kilometerstand bij verkoop mag niet lager zijn dan de laatste registratie op de Car-Pass.",
            "fr": "Le kilométrage indiqué pour la vente ne peut pas être inférieur au dernier relevé du Car-Pass."},
        "legal_source": "Wet van 11 juni 2004 (kilometerfraude / fraude kilométrique) – data consistency check",
        "source_url": "https://www.car-pass.be", "effective_date": date(2006, 12, 1),
    },
    {
        "code": "BE-INSPECTION-SALE", "category": "inspection", "applies_to": "vehicle_file", "check_type": "document_present",
        "params": {"doc_type": "inspection", "valid_field": "inspection_valid_until"}, "severity": "warning",
        "title": {"en": "Technical inspection document available", "nl": "Keuringsdocument beschikbaar", "fr": "Document de contrôle technique disponible"},
        "description": {
            "en": "A used vehicle generally needs a valid technical inspection (inspection for sale of a second-hand vehicle) before it can be re-registered by the buyer. No (valid) inspection document was found.",
            "nl": "Een tweedehandsvoertuig moet in de regel gekeurd zijn (keuring verkoop tweedehandsvoertuig) voordat de koper het kan inschrijven. Er werd geen (geldig) keuringsdocument gevonden.",
            "fr": "Un véhicule d'occasion doit en règle générale passer un contrôle technique (contrôle en vue de la vente) avant que l'acheteur puisse l'immatriculer. Aucun document de contrôle (valable) n'a été trouvé."},
        "legal_source": "KB/AR 15 maart/mars 1968 (algemeen reglement technische eisen / règlement général des conditions techniques), art. 23 e.v.; regional rules (Vlaanderen, Wallonie, Bruxelles) – to be confirmed by legal review",
        "source_url": EJUSTICE, "effective_date": date(1968, 3, 15),
    },
    {
        "code": "BE-VEHICLE-MAIN-CHARACTERISTICS", "category": "consumer_protection", "applies_to": "vehicle_file", "check_type": "vehicle_fields_present",
        "params": {"fields": ["vin", "first_registration_date", "mileage_km", "fuel_type", "brand", "model"]}, "severity": "warning",
        "title": {"en": "Main vehicle characteristics recorded", "nl": "Belangrijkste voertuigkenmerken ingevuld", "fr": "Caractéristiques principales du véhicule renseignées"},
        "description": {
            "en": "Before a consumer is bound by a contract, the main characteristics of the product must be provided. Some key vehicle data is missing from the file.",
            "nl": "Voordat een consument gebonden is, moeten de voornaamste kenmerken van het product meegedeeld worden. Enkele belangrijke voertuiggegevens ontbreken in het dossier.",
            "fr": "Avant qu'un consommateur soit lié, les caractéristiques principales du produit doivent être communiquées. Certaines données clés manquent dans le dossier."},
        "legal_source": "Wetboek van economisch recht / Code de droit économique, art. VI.2",
        "source_url": EJUSTICE, "effective_date": date(2014, 5, 31),
    },
    {
        "code": "BE-PRICE-TOTAL", "category": "pricing", "applies_to": "vehicle_file", "check_type": "vehicle_fields_present",
        "params": {"fields": ["sale_price"]}, "severity": "warning",
        "title": {"en": "Total sale price recorded", "nl": "Totale verkoopprijs ingevuld", "fr": "Prix de vente total renseigné"},
        "description": {
            "en": "Prices offered to consumers must be indicated as the total amount, including VAT and all mandatory costs. No sale price is recorded for this vehicle.",
            "nl": "Prijzen voor consumenten moeten aangeduid worden als totaalbedrag, inclusief btw en alle verplichte kosten. Er is geen verkoopprijs ingevuld.",
            "fr": "Les prix proposés aux consommateurs doivent être indiqués en montant total, TVA et frais obligatoires compris. Aucun prix de vente n'est renseigné."},
        "legal_source": "Wetboek van economisch recht / Code de droit économique, art. VI.3–VI.7",
        "source_url": EJUSTICE, "effective_date": date(2014, 5, 31),
    },
    {
        "code": "BE-BUSINESS-IDENTIFICATION", "category": "business_info", "applies_to": "vehicle_file", "check_type": "organisation_fields_present",
        "params": {"fields": ["legal_name", "enterprise_number", "address_line", "postal_code", "city"]}, "severity": "warning",
        "title": {"en": "Dealer identification complete", "nl": "Identificatie handelaar volledig", "fr": "Identification du négociant complète"},
        "description": {
            "en": "Contracts, invoices and commercial documents must identify the business, including its enterprise number. Your organisation profile is incomplete.",
            "nl": "Contracten, facturen en handelsdocumenten moeten de onderneming identificeren, met inbegrip van het ondernemingsnummer. Uw organisatieprofiel is onvolledig.",
            "fr": "Les contrats, factures et documents commerciaux doivent identifier l'entreprise, y compris son numéro d'entreprise. Le profil de votre organisation est incomplet."},
        "legal_source": "Wetboek van economisch recht / Code de droit économique, art. III.25 (vermelding ondernemingsnummer / mention du numéro d'entreprise); art. VI.2",
        "source_url": EJUSTICE, "effective_date": date(2014, 5, 31),
    },
    {
        "code": "BE-WARRANTY-CONSUMER", "category": "warranty", "applies_to": "contract", "check_type": "contract_warranty_min",
        "params": {"min_months": 12}, "severity": "critical",
        "title": {"en": "Legal warranty respected (consumer sale)", "nl": "Wettelijke garantie gerespecteerd (consumentenkoop)", "fr": "Garantie légale respectée (vente au consommateur)"},
        "description": {
            "en": "In a sale by a professional to a consumer, the legal conformity warranty is 2 years; for second-hand goods the parties may agree on a shorter period, but not less than one year. The contract states a shorter or no warranty period.",
            "nl": "Bij verkoop door een professional aan een consument bedraagt de wettelijke garantie 2 jaar; voor tweedehandsgoederen kan een kortere termijn overeengekomen worden, maar niet minder dan één jaar. Het contract vermeldt een kortere of geen garantietermijn.",
            "fr": "Dans une vente d'un professionnel à un consommateur, la garantie légale de conformité est de 2 ans ; pour les biens d'occasion, les parties peuvent convenir d'un délai plus court, mais pas inférieur à un an. Le contrat mentionne un délai plus court ou aucun délai."},
        "legal_source": "Oud Burgerlijk Wetboek / Ancien Code civil, art. 1649bis–1649octies (as amended by the Law of 20 March 2022)",
        "source_url": EJUSTICE, "effective_date": date(2022, 1, 1),
    },
    {
        "code": "BE-CONTRACT-ESSENTIALS", "category": "contract", "applies_to": "contract", "check_type": "contract_fields_present",
        "params": {"fields": ["buyer_name", "buyer_address", "vin", "mileage_km", "price", "delivery_date", "seller_enterprise_number"]},
        "severity": "warning",
        "title": {"en": "Sales agreement identifies parties, vehicle and price", "nl": "Verkoopovereenkomst identificeert partijen, voertuig en prijs", "fr": "Le contrat identifie les parties, le véhicule et le prix"},
        "description": {
            "en": "A sale requires agreement on the object and the price. For evidential purposes the agreement should clearly identify the parties, the vehicle (VIN, mileage), the price and the delivery. Some of these elements are missing.",
            "nl": "Een koop vereist akkoord over zaak en prijs. Als bewijs moet de overeenkomst de partijen, het voertuig (VIN, kilometerstand), de prijs en de levering duidelijk vermelden. Enkele elementen ontbreken.",
            "fr": "Une vente requiert un accord sur la chose et le prix. À titre de preuve, le contrat doit identifier clairement les parties, le véhicule (VIN, kilométrage), le prix et la livraison. Certains éléments manquent."},
        "legal_source": "Oud Burgerlijk Wetboek / Ancien Code civil, art. 1582–1583; WER/CDE art. VI.2 – content list to be confirmed by legal review",
        "source_url": EJUSTICE, "effective_date": None,
    },
    {
        "code": "BE-ADVERT-NOT-MISLEADING", "category": "advertisement", "applies_to": "advertisement", "check_type": "ad_consistency",
        "params": {}, "severity": "critical",
        "title": {"en": "Advertisement not misleading about key characteristics", "nl": "Advertentie niet misleidend over hoofdkenmerken", "fr": "Annonce non trompeuse sur les caractéristiques essentielles"},
        "description": {
            "en": "Commercial practices that contain false information or are likely to deceive the consumer about main characteristics (such as mileage or history) are prohibited.",
            "nl": "Handelspraktijken die onjuiste informatie bevatten of de consument kunnen misleiden over de voornaamste kenmerken (zoals kilometerstand of historiek) zijn verboden.",
            "fr": "Les pratiques commerciales contenant des informations fausses ou susceptibles d'induire le consommateur en erreur sur les caractéristiques principales (kilométrage, historique) sont interdites."},
        "legal_source": "Wetboek van economisch recht / Code de droit économique, art. VI.97–VI.100",
        "source_url": EJUSTICE, "effective_date": date(2014, 5, 31),
    },
    {
        "code": "BE-ADVERT-PRICE", "category": "pricing", "applies_to": "advertisement", "check_type": "ad_price_total",
        "params": {}, "severity": "warning",
        "title": {"en": "Advertised price is a total price incl. VAT", "nl": "Geadverteerde prijs is totaalprijs incl. btw", "fr": "Prix annoncé = prix total TVAC"},
        "description": {
            "en": "The advertised price must be the total price including VAT and mandatory costs.",
            "nl": "De geadverteerde prijs moet de totaalprijs inclusief btw en verplichte kosten zijn.",
            "fr": "Le prix annoncé doit être le prix total, TVA et frais obligatoires compris."},
        "legal_source": "Wetboek van economisch recht / Code de droit économique, art. VI.3–VI.7",
        "source_url": EJUSTICE, "effective_date": date(2014, 5, 31),
    },
    {
        "code": "BE-ADVERT-CO2", "category": "advertisement", "applies_to": "advertisement", "check_type": "ad_mentions",
        "params": {"patterns": ["co2", "g/km", "l/100"]}, "severity": "info", "is_active": False,
        "title": {"en": "Fuel consumption / CO2 information in advertisement", "nl": "Verbruik/CO2-informatie in advertentie", "fr": "Information consommation/CO2 dans l'annonce"},
        "description": {
            "en": "Car advertising may need to include official fuel consumption and CO2 information. Applicability to used vehicles must be confirmed (rule inactive by default).",
            "nl": "Autoreclame moet mogelijk officiële verbruiks- en CO2-informatie bevatten. Toepasselijkheid op tweedehandsvoertuigen moet bevestigd worden (regel standaard inactief).",
            "fr": "La publicité automobile peut devoir mentionner la consommation et les émissions de CO2 officielles. L'application aux véhicules d'occasion doit être confirmée (règle inactive par défaut)."},
        "legal_source": "KB/AR 19 maart/mars 2004 betreffende de consumenteninformatie over het brandstofverbruik en de CO2-uitstoot – applicability to used cars to be confirmed",
        "source_url": EJUSTICE, "effective_date": date(2004, 3, 19),
    },
]
