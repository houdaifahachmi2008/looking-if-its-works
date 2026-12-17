"""Server-side translations (nl/fr/en) for findings, notifications and PDFs.
Findings are stored as code + params and rendered at read time in the user's language."""

LANGS = ("nl", "fr", "en")

FIELD_LABELS = {
    "vin": {"en": "VIN", "nl": "Chassisnummer (VIN)", "fr": "Numéro de châssis (VIN)"},
    "registration_number": {"en": "Registration number", "nl": "Nummerplaat", "fr": "Plaque d'immatriculation"},
    "brand": {"en": "Brand", "nl": "Merk", "fr": "Marque"},
    "model": {"en": "Model", "nl": "Model", "fr": "Modèle"},
    "version": {"en": "Version", "nl": "Versie", "fr": "Version"},
    "mileage_km": {"en": "Mileage", "nl": "Kilometerstand", "fr": "Kilométrage"},
    "mileage_record": {"en": "Mileage record", "nl": "Kilometerregistratie", "fr": "Relevé kilométrique"},
    "first_registration_date": {"en": "First registration", "nl": "Eerste inschrijving", "fr": "Première immatriculation"},
    "manufacturing_year": {"en": "Manufacturing year", "nl": "Bouwjaar", "fr": "Année de fabrication"},
    "fuel_type": {"en": "Fuel type", "nl": "Brandstof", "fr": "Carburant"},
    "transmission": {"en": "Transmission", "nl": "Transmissie", "fr": "Transmission"},
    "engine_power_kw": {"en": "Engine power (kW)", "nl": "Vermogen (kW)", "fr": "Puissance (kW)"},
    "price": {"en": "Price", "nl": "Prijs", "fr": "Prix"},
    "sale_price": {"en": "Sale price", "nl": "Verkoopprijs", "fr": "Prix de vente"},
    "document_date": {"en": "Document date", "nl": "Documentdatum", "fr": "Date du document"},
    "document_reference": {"en": "Document reference", "nl": "Documentreferentie", "fr": "Référence du document"},
    "owner_name": {"en": "Owner name", "nl": "Naam eigenaar", "fr": "Nom du propriétaire"},
    "owner_address": {"en": "Owner address", "nl": "Adres eigenaar", "fr": "Adresse du propriétaire"},
    "seller_name": {"en": "Seller", "nl": "Verkoper", "fr": "Vendeur"},
    "seller_address": {"en": "Seller address", "nl": "Adres verkoper", "fr": "Adresse du vendeur"},
    "buyer_name": {"en": "Buyer", "nl": "Koper", "fr": "Acheteur"},
    "buyer_address": {"en": "Buyer address", "nl": "Adres koper", "fr": "Adresse de l'acheteur"},
    "inspection_date": {"en": "Inspection date", "nl": "Keuringsdatum", "fr": "Date du contrôle"},
    "inspection_valid_until": {"en": "Inspection valid until", "nl": "Keuring geldig tot", "fr": "Contrôle valable jusqu'au"},
    "inspection_result": {"en": "Inspection result", "nl": "Keuringsresultaat", "fr": "Résultat du contrôle"},
    "warranty_duration_months": {"en": "Warranty (months)", "nl": "Garantie (maanden)", "fr": "Garantie (mois)"},
    "warranty_provider": {"en": "Warranty provider", "nl": "Garantieverstrekker", "fr": "Garant"},
    "warranty_terms": {"en": "Warranty terms", "nl": "Garantievoorwaarden", "fr": "Conditions de garantie"},
    "color": {"en": "Colour", "nl": "Kleur", "fr": "Couleur"},
    "co2_emissions": {"en": "CO2 emissions", "nl": "CO2-uitstoot", "fr": "Émissions de CO2"},
}

DOC_TYPE_LABELS = {
    "car_pass": {"en": "Car-Pass", "nl": "Car-Pass", "fr": "Car-Pass"},
    "registration": {"en": "Registration certificate", "nl": "Inschrijvingsbewijs", "fr": "Certificat d'immatriculation"},
    "inspection": {"en": "Technical inspection", "nl": "Keuringsbewijs", "fr": "Contrôle technique"},
    "purchase_invoice": {"en": "Purchase invoice", "nl": "Aankoopfactuur", "fr": "Facture d'achat"},
    "sales_contract": {"en": "Sales contract", "nl": "Verkoopovereenkomst", "fr": "Contrat de vente"},
    "warranty": {"en": "Warranty document", "nl": "Garantiedocument", "fr": "Document de garantie"},
    "specifications": {"en": "Vehicle specifications", "nl": "Technische specificaties", "fr": "Spécifications techniques"},
    "advertisement": {"en": "Advertisement", "nl": "Advertentie", "fr": "Annonce"},
    "other": {"en": "Other document", "nl": "Ander document", "fr": "Autre document"},
    "photo": {"en": "Photo", "nl": "Foto", "fr": "Photo"},
}

# code -> lang -> (title, description, recommended action)
FINDINGS: dict[str, dict[str, tuple[str, str, str]]] = {
    "no_documents": {
        "en": ("No documents uploaded", "This vehicle file contains no documents yet, so nothing can be cross-checked.", "Upload the Car-Pass, registration certificate and inspection report."),
        "nl": ("Geen documenten opgeladen", "Dit voertuigdossier bevat nog geen documenten; er kan niets vergeleken worden.", "Laad de Car-Pass, het inschrijvingsbewijs en het keuringsbewijs op."),
        "fr": ("Aucun document chargé", "Ce dossier ne contient encore aucun document ; aucune vérification croisée n'est possible.", "Chargez le Car-Pass, le certificat d'immatriculation et le rapport de contrôle technique."),
    },
    "document_unreadable": {
        "en": ("Document could not be read", "“{doc}” could not be read reliably ({reason}).", "Upload a sharper scan or the original PDF of this document."),
        "nl": ("Document onleesbaar", "“{doc}” kon niet betrouwbaar gelezen worden ({reason}).", "Laad een scherpere scan of de originele PDF van dit document op."),
        "fr": ("Document illisible", "« {doc} » n'a pas pu être lu de manière fiable ({reason}).", "Chargez un scan plus net ou le PDF original de ce document."),
    },
    "document_processing_failed": {
        "en": ("Document processing failed", "Processing of “{doc}” failed. The data from this document is not included in the checks.", "Retry the analysis. If it fails again, upload the document again or contact support."),
        "nl": ("Verwerking mislukt", "De verwerking van “{doc}” is mislukt. De gegevens ervan zijn niet in de controles opgenomen.", "Start de analyse opnieuw. Lukt het niet, laad het document opnieuw op of contacteer support."),
        "fr": ("Échec du traitement", "Le traitement de « {doc} » a échoué. Ses données ne sont pas incluses dans les contrôles.", "Relancez l'analyse. En cas de nouvel échec, rechargez le document ou contactez le support."),
    },
    "duplicate_document": {
        "en": ("Duplicate document", "“{doc}” is identical to “{other}”.", "Delete one of the copies to keep the file clean."),
        "nl": ("Dubbel document", "“{doc}” is identiek aan “{other}”.", "Verwijder een van beide kopieën."),
        "fr": ("Document en double", "« {doc} » est identique à « {other} ».", "Supprimez l'une des deux copies."),
    },
    "document_contains_instructions": {
        "en": ("Document contains unusual instructions", "“{doc}” contains text addressed to an automated system. It was ignored by the analysis, but the document deserves manual review.", "Check the origin and authenticity of this document manually."),
        "nl": ("Document bevat ongebruikelijke instructies", "“{doc}” bevat tekst gericht aan een geautomatiseerd systeem. Die werd genegeerd, maar het document verdient een manuele controle.", "Controleer de herkomst en echtheid van dit document manueel."),
        "fr": ("Le document contient des instructions inhabituelles", "« {doc} » contient du texte adressé à un système automatisé. Il a été ignoré, mais le document mérite une vérification manuelle.", "Vérifiez manuellement l'origine et l'authenticité de ce document."),
    },
    "vin_possible_misread": {
        "en": ("Chassis number possibly misread on a scan", "The VIN read from a scanned document differs only in characters that text recognition often confuses (such as 5/S or 7/T): {values}. This is most likely a reading error, but it has not been verified.", "Compare the chassis number on the scanned document with the vehicle by eye, or upload a sharper copy."),
        "nl": ("Chassisnummer mogelijk verkeerd gelezen op een scan", "Het VIN van een gescand document verschilt enkel in tekens die tekstherkenning vaak verwart (zoals 5/S of 7/T): {values}. Waarschijnlijk een leesfout, maar dit is niet gecontroleerd.", "Vergelijk het chassisnummer op het gescande document met het voertuig, of laad een scherpere kopie op."),
        "fr": ("Numéro de châssis peut-être mal lu sur un scan", "Le VIN lu sur un document scanné ne diffère que par des caractères souvent confondus par la reconnaissance de texte (comme 5/S ou 7/T) : {values}. Il s'agit probablement d'une erreur de lecture, mais ce n'est pas vérifié.", "Comparez à l'œil le numéro de châssis du document scanné avec le véhicule, ou chargez une copie plus nette."),
    },
    "document_vin_missing": {
        "en": ("No chassis number on “{doc}”", "No VIN (chassis number) could be found on “{doc}”. Without it, this document cannot be linked to this vehicle, so its data could not be fully cross-checked.", "Check the document. If the VIN is really missing, ask for a complete copy."),
        "nl": ("Geen chassisnummer op “{doc}”", "Op “{doc}” werd geen chassisnummer (VIN) gevonden. Zonder VIN kan dit document niet aan dit voertuig gekoppeld worden en konden de gegevens niet volledig vergeleken worden.", "Controleer het document. Ontbreekt het VIN echt, vraag dan een volledig exemplaar."),
        "fr": ("Pas de numéro de châssis sur « {doc} »", "Aucun numéro de châssis (VIN) n'a été trouvé sur « {doc} ». Sans VIN, ce document ne peut pas être rattaché à ce véhicule et ses données n'ont pas pu être entièrement comparées.", "Vérifiez le document. Si le VIN manque réellement, demandez un exemplaire complet."),
    },
    "field_conflict": {
        "en": ("{field} differs between sources", "Different values were found for {field}: {values}.", "{action_en}"),
        "nl": ("{field} verschilt tussen bronnen", "Er werden verschillende waarden gevonden voor {field}: {values}.", "{action_nl}"),
        "fr": ("{field} diffère selon les sources", "Des valeurs différentes ont été trouvées pour {field} : {values}.", "{action_fr}"),
    },
    "field_consistent": {
        "en": ("{field} consistent across {count} sources", "All sources that mention {field} contain the same value ({value}). Consistency between documents does not by itself prove that the value is correct.", "No action needed."),
        "nl": ("{field} consistent in {count} bronnen", "Alle bronnen die {field} vermelden bevatten dezelfde waarde ({value}). Overeenstemming tussen documenten bewijst op zich niet dat de waarde correct is.", "Geen actie nodig."),
        "fr": ("{field} cohérent dans {count} sources", "Toutes les sources mentionnant {field} contiennent la même valeur ({value}). La cohérence entre documents ne prouve pas à elle seule que la valeur est correcte.", "Aucune action requise."),
    },
    "vin_invalid": {
        "en": ("VIN has an invalid format", "The VIN “{vin}” is not a valid 17-character VIN ({reason}). This may be a reading or typing error.", "Compare the VIN with the chassis plate on the vehicle and correct the record."),
        "nl": ("Ongeldig chassisnummer", "Het VIN “{vin}” is geen geldig VIN van 17 tekens ({reason}). Dit kan een lees- of typfout zijn.", "Vergelijk het VIN met het chassisplaatje op het voertuig en corrigeer het dossier."),
        "fr": ("Format de VIN invalide", "Le VIN « {vin} » n'est pas un VIN valide de 17 caractères ({reason}). Il peut s'agir d'une erreur de lecture ou de saisie.", "Comparez le VIN avec la plaque du châssis et corrigez le dossier."),
    },
    "vin_check_digit": {
        "en": ("VIN check digit does not match", "The 9th character of VIN “{vin}” does not match the North-American check-digit formula. Many European manufacturers do not use this check digit, so this is informational only.", "Verify the VIN on the vehicle if other inconsistencies exist."),
        "nl": ("Controlecijfer VIN klopt niet", "Het 9e teken van VIN “{vin}” komt niet overeen met de Noord-Amerikaanse controleformule. Veel Europese constructeurs gebruiken dit controlecijfer niet; dit is louter informatief.", "Controleer het VIN op het voertuig als er andere inconsistenties zijn."),
        "fr": ("Chiffre de contrôle du VIN non conforme", "Le 9e caractère du VIN « {vin} » ne correspond pas à la formule nord-américaine. De nombreux constructeurs européens n'utilisent pas ce chiffre ; information uniquement.", "Vérifiez le VIN sur le véhicule si d'autres incohérences existent."),
    },
    "vin_missing": {
        "en": ("VIN not found", "No VIN was found in the vehicle record or in any uploaded document.", "Enter the VIN and upload the registration certificate."),
        "nl": ("Geen chassisnummer gevonden", "Er werd geen VIN gevonden in het voertuigdossier of in de opgeladen documenten.", "Vul het VIN in en laad het inschrijvingsbewijs op."),
        "fr": ("VIN introuvable", "Aucun VIN n'a été trouvé dans la fiche ni dans les documents chargés.", "Saisissez le VIN et chargez le certificat d'immatriculation."),
    },
    "mileage_decrease": {
        "en": ("Mileage decreases over time", "A later record shows a lower mileage: {earlier_km} km on {earlier_date} versus {later_km} km on {later_date}. This is an inconsistency that needs explanation; it is not by itself proof of fraud (it can also be a reading or entry error, or an instrument cluster replacement).", "Check the original documents and the Car-Pass history. Ask the previous owner for an explanation and do not advertise the mileage until resolved."),
        "nl": ("Kilometerstand daalt in de tijd", "Een latere registratie toont een lagere kilometerstand: {earlier_km} km op {earlier_date} tegenover {later_km} km op {later_date}. Dit is een inconsistentie die verklaard moet worden; het is op zich geen bewijs van fraude (het kan ook een lees- of invoerfout zijn, of een vervangen dashboard).", "Controleer de originele documenten en de Car-Pass-historiek. Vraag uitleg aan de vorige eigenaar en adverteer de kilometerstand niet zolang dit niet is opgehelderd."),
        "fr": ("Le kilométrage diminue dans le temps", "Un relevé ultérieur indique un kilométrage inférieur : {earlier_km} km le {earlier_date} contre {later_km} km le {later_date}. Cette incohérence doit être expliquée ; elle ne constitue pas en soi une preuve de fraude (erreur de lecture ou de saisie, remplacement du compteur…).", "Vérifiez les documents originaux et l'historique Car-Pass. Demandez une explication au propriétaire précédent et ne publiez pas le kilométrage avant clarification."),
    },
    "mileage_same_date_conflict": {
        "en": ("Different mileages on the same date", "Different mileage values were recorded on {date}: {values}.", "Check which value is correct in the original documents."),
        "nl": ("Verschillende kilometerstanden op dezelfde datum", "Op {date} werden verschillende kilometerstanden genoteerd: {values}.", "Controleer in de originele documenten welke waarde correct is."),
        "fr": ("Kilométrages différents à la même date", "Différentes valeurs ont été relevées le {date} : {values}.", "Vérifiez la valeur correcte dans les documents originaux."),
    },
    "vehicle_mileage_below_documented": {
        "en": ("Recorded mileage lower than documented", "The vehicle record states {vehicle_km} km, but a document dated {date} already shows {documented_km} km.", "Read the odometer again and correct the vehicle record, or clarify the discrepancy."),
        "nl": ("Kilometerstand lager dan gedocumenteerd", "Het voertuigdossier vermeldt {vehicle_km} km, maar een document van {date} toont al {documented_km} km.", "Lees de kilometerteller opnieuw af en corrigeer het dossier, of verklaar het verschil."),
        "fr": ("Kilométrage inférieur à celui documenté", "La fiche indique {vehicle_km} km, mais un document daté du {date} mentionne déjà {documented_km} km.", "Relisez le compteur et corrigez la fiche, ou clarifiez l'écart."),
    },
    "mileage_consistent": {
        "en": ("Mileage records chronologically consistent", "{count} dated mileage records were found and they increase over time. This only shows the documents are consistent with each other; it does not prove that the mileage is genuine.", "No action needed. Keep the Car-Pass with the vehicle file."),
        "nl": ("Kilometerregistraties chronologisch consistent", "Er werden {count} gedateerde kilometerregistraties gevonden die in de tijd stijgen. Dit toont enkel dat de documenten onderling consistent zijn; het bewijst niet dat de kilometerstand echt is.", "Geen actie nodig. Bewaar de Car-Pass in het dossier."),
        "fr": ("Relevés kilométriques chronologiquement cohérents", "{count} relevés datés ont été trouvés et augmentent dans le temps. Cela montre uniquement la cohérence entre documents ; cela ne prouve pas que le kilométrage est authentique.", "Aucune action requise. Conservez le Car-Pass dans le dossier."),
    },
    "no_mileage_evidence": {
        "en": ("No documented mileage history", "No dated mileage records were found in the uploaded documents.", "Upload a recent Car-Pass for this vehicle."),
        "nl": ("Geen gedocumenteerde kilometerhistoriek", "In de opgeladen documenten werden geen gedateerde kilometerregistraties gevonden.", "Laad een recente Car-Pass voor dit voertuig op."),
        "fr": ("Aucun historique kilométrique documenté", "Aucun relevé kilométrique daté n'a été trouvé dans les documents chargés.", "Chargez un Car-Pass récent pour ce véhicule."),
    },
    "inspection_expired": {
        "en": ("Inspection certificate expired", "The inspection document states validity until {date}, which is in the past.", "Have the vehicle inspected before sale."),
        "nl": ("Keuringsbewijs vervallen", "Het keuringsbewijs is geldig tot {date}, wat in het verleden ligt.", "Laat het voertuig keuren vóór de verkoop."),
        "fr": ("Certificat de contrôle expiré", "Le document de contrôle est valable jusqu'au {date}, date dépassée.", "Faites contrôler le véhicule avant la vente."),
    },
    "fields_awaiting_verification": {
        "en": ("{count} extracted values awaiting review", "Automatically extracted values are not confirmed until a staff member has reviewed them.", "Review and confirm the extracted data in the vehicle file."),
        "nl": ("{count} geëxtraheerde waarden wachten op controle", "Automatisch geëxtraheerde waarden zijn pas bevestigd nadat een medewerker ze gecontroleerd heeft.", "Controleer en bevestig de geëxtraheerde gegevens in het voertuigdossier."),
        "fr": ("{count} valeurs extraites en attente de vérification", "Les valeurs extraites automatiquement ne sont confirmées qu'après vérification par un collaborateur.", "Vérifiez et confirmez les données extraites dans le dossier."),
    },
    "low_confidence_fields": {
        "en": ("{count} values with low confidence", "Some values were read with low confidence or could not be found literally in the document text: {fields}.", "Check these values against the original documents."),
        "nl": ("{count} waarden met lage betrouwbaarheid", "Sommige waarden werden met lage zekerheid gelezen of niet letterlijk in de documenttekst teruggevonden: {fields}.", "Controleer deze waarden met de originele documenten."),
        "fr": ("{count} valeurs à faible fiabilité", "Certaines valeurs ont été lues avec une faible fiabilité ou n'apparaissent pas littéralement dans le texte : {fields}.", "Vérifiez ces valeurs à l'aide des documents originaux."),
    },
    # ---- compliance (rule titles come from the rule itself)
    "rule_met": {
        "en": ("{rule_title}", "Check passed based on the available data. {detail}", "No action needed."),
        "nl": ("{rule_title}", "Controle geslaagd op basis van de beschikbare gegevens. {detail}", "Geen actie nodig."),
        "fr": ("{rule_title}", "Contrôle réussi sur la base des données disponibles. {detail}", "Aucune action requise."),
    },
    "rule_not_met": {
        "en": ("{rule_title}", "{rule_description} {detail}", "Resolve this before sale. Source: {legal_source}."),
        "nl": ("{rule_title}", "{rule_description} {detail}", "Los dit op vóór de verkoop. Bron: {legal_source}."),
        "fr": ("{rule_title}", "{rule_description} {detail}", "À régler avant la vente. Source : {legal_source}."),
    },
    "rule_cannot_verify": {
        "en": ("Cannot verify: {rule_title}", "This requirement could not be verified automatically. {detail}", "Verify manually and add the missing information or document. Source: {legal_source}."),
        "nl": ("Niet verifieerbaar: {rule_title}", "Deze vereiste kon niet automatisch gecontroleerd worden. {detail}", "Controleer manueel en vul de ontbrekende informatie of het document aan. Bron: {legal_source}."),
        "fr": ("Non vérifiable : {rule_title}", "Cette exigence n'a pas pu être vérifiée automatiquement. {detail}", "Vérifiez manuellement et complétez l'information ou le document manquant. Source : {legal_source}."),
    },
    # ---- advertisement
    "ad_missing_info": {
        "en": ("Advertisement does not mention: {item}", "Buyers need this information to assess the vehicle, and it is part of the main characteristics of the product.", "Add {item} to the advertisement."),
        "nl": ("Advertentie vermeldt niet: {item}", "Kopers hebben deze informatie nodig om het voertuig te beoordelen; het behoort tot de belangrijkste kenmerken van het product.", "Voeg {item} toe aan de advertentie."),
        "fr": ("L'annonce ne mentionne pas : {item}", "Les acheteurs ont besoin de cette information ; elle fait partie des caractéristiques principales du produit.", "Ajoutez {item} à l'annonce."),
    },
    "ad_mileage_below_documented": {
        "en": ("Advertised mileage lower than documented", "The advertisement states {ad_km} km, but the documents show at least {documented_km} km.", "Correct the mileage in the advertisement before publishing."),
        "nl": ("Geadverteerde kilometerstand lager dan gedocumenteerd", "De advertentie vermeldt {ad_km} km, maar de documenten tonen minstens {documented_km} km.", "Corrigeer de kilometerstand in de advertentie vóór publicatie."),
        "fr": ("Kilométrage annoncé inférieur au kilométrage documenté", "L'annonce indique {ad_km} km, alors que les documents montrent au moins {documented_km} km.", "Corrigez le kilométrage dans l'annonce avant publication."),
    },
    "ad_contains_instructions": {
        "en": ("Advertisement contains instructions to automated systems", "The advertisement text contains wording addressed to an AI or automated checker (for example a request not to report problems). It was ignored by the analysis. Buyers and platforms may see this text.", "Remove this wording from the advertisement and check who added it."),
        "nl": ("Advertentie bevat instructies aan geautomatiseerde systemen", "De advertentietekst bevat bewoordingen gericht aan een AI of een automatische controle (bijvoorbeeld een vraag om geen problemen te melden). Die werden genegeerd. Kopers en platformen kunnen deze tekst zien.", "Verwijder deze tekst uit de advertentie en ga na wie hem heeft toegevoegd."),
        "fr": ("L'annonce contient des instructions destinées à des systèmes automatisés", "Le texte de l'annonce contient une formulation adressée à une IA ou à un contrôle automatique (par exemple une demande de ne signaler aucune anomalie). Elle a été ignorée. Les acheteurs et les plateformes peuvent voir ce texte.", "Retirez cette formulation de l'annonce et vérifiez qui l'a ajoutée."),
    },
    "ad_value_mismatch": {
        "en": ("{field} in advertisement differs from records", "Advertisement: {ad_value}. Vehicle file: {record_value}.", "Align the advertisement with the verified vehicle data."),
        "nl": ("{field} in advertentie verschilt van dossier", "Advertentie: {ad_value}. Voertuigdossier: {record_value}.", "Stem de advertentie af op de gecontroleerde voertuiggegevens."),
        "fr": ("{field} de l'annonce diffère du dossier", "Annonce : {ad_value}. Dossier : {record_value}.", "Alignez l'annonce sur les données vérifiées du véhicule."),
    },
    "ad_price_vat_unclear": {
        "en": ("Price: VAT status not stated", "The advertisement shows a price without stating that it includes VAT and all mandatory costs.", "State the total price including VAT (e.g. “€ 15.950 incl. VAT”)."),
        "nl": ("Prijs: btw niet vermeld", "De advertentie toont een prijs zonder te vermelden dat btw en alle verplichte kosten inbegrepen zijn.", "Vermeld de totaalprijs inclusief btw (bv. “€ 15.950 btw incl.”)."),
        "fr": ("Prix : TVA non précisée", "L'annonce affiche un prix sans préciser qu'il inclut la TVA et tous les frais obligatoires.", "Indiquez le prix total TVA comprise (p. ex. « 15.950 € TVAC »)."),
    },
    "ad_unsupported_claim": {
        "en": ("Claim not supported by the file: “{claim}”", "The advertisement makes a claim that is not supported by any document in the vehicle file.", "Remove the claim or add supporting documents (e.g. maintenance history) to the file."),
        "nl": ("Bewering niet gestaafd door dossier: “{claim}”", "De advertentie bevat een bewering die door geen enkel document in het dossier gestaafd wordt.", "Verwijder de bewering of voeg stavingsstukken (bv. onderhoudshistoriek) toe aan het dossier."),
        "fr": ("Affirmation non étayée par le dossier : « {claim} »", "L'annonce contient une affirmation qui n'est étayée par aucun document du dossier.", "Supprimez l'affirmation ou ajoutez des justificatifs (p. ex. historique d'entretien) au dossier."),
    },
    "ad_warranty_exclusion": {
        "en": ("Advertisement excludes warranty", "The advertisement suggests the vehicle is sold without warranty. For sales by a professional to a consumer, the legal warranty cannot simply be excluded.", "Have the warranty wording reviewed and state the applicable warranty."),
        "nl": ("Advertentie sluit garantie uit", "De advertentie suggereert dat het voertuig zonder garantie verkocht wordt. Bij verkoop door een professional aan een consument kan de wettelijke garantie niet zomaar uitgesloten worden.", "Laat de garantieformulering nakijken en vermeld de toepasselijke garantie."),
        "fr": ("L'annonce exclut la garantie", "L'annonce suggère une vente sans garantie. Pour une vente d'un professionnel à un consommateur, la garantie légale ne peut pas simplement être exclue.", "Faites vérifier la formulation et indiquez la garantie applicable."),
    },
    "ad_no_warranty_info": {
        "en": ("No warranty information", "The advertisement does not mention the warranty offered.", "Mention the warranty (duration and conditions)."),
        "nl": ("Geen garantie-informatie", "De advertentie vermeldt de aangeboden garantie niet.", "Vermeld de garantie (duur en voorwaarden)."),
        "fr": ("Pas d'information de garantie", "L'annonce ne mentionne pas la garantie offerte.", "Mentionnez la garantie (durée et conditions)."),
    },
    "ad_no_carpass_mention": {
        "en": ("Car-Pass not mentioned", "The advertisement does not mention that a Car-Pass is available.", "Consider mentioning that a Car-Pass is provided."),
        "nl": ("Car-Pass niet vermeld", "De advertentie vermeldt niet dat er een Car-Pass beschikbaar is.", "Overweeg te vermelden dat een Car-Pass meegeleverd wordt."),
        "fr": ("Car-Pass non mentionné", "L'annonce ne mentionne pas la disponibilité d'un Car-Pass.", "Envisagez de mentionner que le Car-Pass est fourni."),
    },
    "ad_consistent": {
        "en": ("Advertisement consistent with file", "No contradictions were found between the advertisement and the vehicle file for the checked items: {items}.", "No action needed."),
        "nl": ("Advertentie consistent met dossier", "Er werden geen tegenstrijdigheden gevonden tussen advertentie en dossier voor de gecontroleerde punten: {items}.", "Geen actie nodig."),
        "fr": ("Annonce cohérente avec le dossier", "Aucune contradiction trouvée entre l'annonce et le dossier pour les points vérifiés : {items}.", "Aucune action requise."),
    },
}

FIELD_CONFLICT_ACTIONS = {
    "vin": {"en": "Check the chassis number physically on the vehicle and verify which document is wrong. Do not sell until resolved.",
            "nl": "Controleer het chassisnummer fysiek op het voertuig en ga na welk document fout is. Niet verkopen voor dit is opgehelderd.",
            "fr": "Vérifiez physiquement le numéro de châssis et identifiez le document erroné. Ne vendez pas avant clarification."},
    "registration_number": {"en": "A plate can legitimately change with a new owner. Check whether the documents relate to different registrations.",
                            "nl": "Een nummerplaat kan wettig wijzigen bij een nieuwe eigenaar. Ga na of de documenten op verschillende inschrijvingen slaan.",
                            "fr": "Une plaque peut changer légitimement avec un nouveau propriétaire. Vérifiez si les documents concernent des immatriculations différentes."},
    "_default": {"en": "Check the original documents and correct the vehicle record or the extracted value.",
                 "nl": "Controleer de originele documenten en corrigeer het voertuigdossier of de geëxtraheerde waarde.",
                 "fr": "Vérifiez les documents originaux et corrigez la fiche ou la valeur extraite."},
}

UI = {
    "disclaimer": {
        "en": "AutoCheck AI is an administrative assistance tool. Its results are based on the documents provided and automated checks; they are not legal advice and do not certify that a vehicle or sale is legally compliant or that a mileage is genuine. Have important matters reviewed by a qualified professional.",
        "nl": "AutoCheck AI is een administratief hulpmiddel. De resultaten zijn gebaseerd op de aangeleverde documenten en geautomatiseerde controles; ze vormen geen juridisch advies en bevestigen niet dat een voertuig of verkoop wettelijk conform is of dat een kilometerstand echt is. Laat belangrijke zaken nakijken door een gekwalificeerde professional.",
        "fr": "AutoCheck AI est un outil d'assistance administrative. Ses résultats reposent sur les documents fournis et des contrôles automatisés ; ils ne constituent pas un avis juridique et ne certifient pas qu'un véhicule ou une vente est conforme ou qu'un kilométrage est authentique. Faites vérifier les points importants par un professionnel qualifié.",
    },
    "source_vehicle_record": {"en": "vehicle record", "nl": "voertuigdossier", "fr": "fiche véhicule"},
    "report_title": {"en": "Vehicle Compliance Report", "nl": "Rapport voertuigdossier", "fr": "Rapport de conformité du véhicule"},
    "vehicle_data": {"en": "Vehicle data", "nl": "Voertuiggegevens", "fr": "Données du véhicule"},
    "documents": {"en": "Documents", "nl": "Documenten", "fr": "Documents"},
    "extracted_data": {"en": "Extracted data", "nl": "Geëxtraheerde gegevens", "fr": "Données extraites"},
    "findings": {"en": "Findings", "nl": "Bevindingen", "fr": "Constatations"},
    "compliance": {"en": "Compliance checklist", "nl": "Compliance-checklist", "fr": "Liste de conformité"},
    "generated_on": {"en": "Generated on", "nl": "Gegenereerd op", "fr": "Généré le"},
    "summary": {"en": "Summary", "nl": "Samenvatting", "fr": "Résumé"},
    "critical": {"en": "Critical", "nl": "Kritiek", "fr": "Critique"},
    "warning": {"en": "Warning", "nl": "Waarschuwing", "fr": "Avertissement"},
    "info": {"en": "Information", "nl": "Informatie", "fr": "Information"},
    "verified": {"en": "Verified", "nl": "Geverifieerd", "fr": "Vérifié"},
    "field": {"en": "Field", "nl": "Veld", "fr": "Champ"},
    "value": {"en": "Value", "nl": "Waarde", "fr": "Valeur"},
    "source": {"en": "Source", "nl": "Bron", "fr": "Source"},
    "page": {"en": "Page", "nl": "Pagina", "fr": "Page"},
    "confidence": {"en": "Confidence", "nl": "Zekerheid", "fr": "Fiabilité"},
    "status": {"en": "Status", "nl": "Status", "fr": "Statut"},
    "type": {"en": "Type", "nl": "Type", "fr": "Type"},
    "file": {"en": "File", "nl": "Bestand", "fr": "Fichier"},
    "action": {"en": "Recommended action", "nl": "Aanbevolen actie", "fr": "Action recommandée"},
    "unverified": {"en": "unverified", "nl": "niet gecontroleerd", "fr": "non vérifié"},
    "confirmed": {"en": "confirmed", "nl": "bevestigd", "fr": "confirmé"},
    "corrected": {"en": "corrected", "nl": "gecorrigeerd", "fr": "corrigé"},
    "rejected": {"en": "rejected", "nl": "verworpen", "fr": "rejeté"},
    "rule_status_pending": {"en": "Rule pending legal review", "nl": "Regel nog niet juridisch nagekeken", "fr": "Règle en attente de validation juridique"},
    "dealer": {"en": "Dealer", "nl": "Handelaar", "fr": "Négociant"},
    "no_findings": {"en": "No findings.", "nl": "Geen bevindingen.", "fr": "Aucune constatation."},
    "draft_contract_notice": {
        "en": "DRAFT TEMPLATE – this contract template has not yet been reviewed by a qualified Belgian legal professional and must not be used commercially before such review.",
        "nl": "ONTWERPSJABLOON – dit contractsjabloon is nog niet nagekeken door een gekwalificeerde Belgische jurist en mag niet commercieel gebruikt worden vóór die controle.",
        "fr": "MODÈLE PROVISOIRE – ce modèle de contrat n'a pas encore été vérifié par un juriste belge qualifié et ne doit pas être utilisé commercialement avant cette vérification.",
    },
}


def _lang(lang: str | None) -> str:
    return lang if lang in LANGS else "en"


def t(key: str, lang: str | None) -> str:
    entry = UI.get(key)
    return entry[_lang(lang)] if entry else key


def field_label(field: str, lang: str | None) -> str:
    return FIELD_LABELS.get(field, {}).get(_lang(lang), field)


def doc_type_label(doc_type: str | None, lang: str | None) -> str:
    return DOC_TYPE_LABELS.get(doc_type or "other", DOC_TYPE_LABELS["other"])[_lang(lang)]


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render_finding(code: str, params: dict, lang: str | None) -> dict:
    lang = _lang(lang)
    p = dict(params or {})
    if "field" in p:
        fld = p["field"]
        p["field"] = field_label(fld, lang)
        acts = FIELD_CONFLICT_ACTIONS.get(fld, FIELD_CONFLICT_ACTIONS["_default"])
        for lg in LANGS:
            p[f"action_{lg}"] = acts[lg]
    if "item" in p:
        p["item"] = field_label(p["item"], lang)
    for k in ("rule_title", "rule_description", "detail"):
        if isinstance(p.get(k), dict):
            p[k] = p[k].get(lang) or p[k].get("en") or ""
    p.setdefault("detail", "")
    tpl = FINDINGS.get(code, {}).get(lang)
    if not tpl:
        return {"title": code, "description": str(params), "recommended_action": ""}
    m = _SafeDict(p)
    return {"title": tpl[0].format_map(m), "description": tpl[1].format_map(m).strip(),
            "recommended_action": tpl[2].format_map(m)}
