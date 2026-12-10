# Checklist de rendu

## A remettre

- [ ] depot lisible avec instructions d'installation ;
- [ ] prototype executable sur au moins un dossier complet ;
- [ ] schema ou contrat de l'EvidenceStore ;
- [ ] au moins une decision avec citations verifiables ;
- [ ] score de fraude et explication des signaux ;
- [ ] cas d'erreur ou de revue humaine ;
- [ ] evaluation avec protocole et chiffres ;
- [ ] limites, cout, latence et risques ;
- [ ] presentation de 5 a 8 minutes ;
- [ ] aucune donnee personnelle ni secret dans le depot.

## Format de demonstration

1. Presenter le dossier entrant.
2. Montrer les sorties des specialistes.
3. Montrer l'EvidenceStore et les identifiants de preuves.
4. Afficher la decision, les citations et le score de fraude.
5. Executer un cas degrade et expliquer le comportement attendu.

## Questions de soutenance

- Quelle partie est deterministe et quelle partie est probabiliste ?
- Comment empechez-vous l'arbitre d'utiliser une piece brute ?
- Comment detectez-vous une citation inventee ?
- Quels cas doivent obligatoirement etre transmis a un humain ?
- Qu'avez-vous mesure, et quelles erreurs restent non mesurees ?
---

## Rendu equipe E30

- [x] depot lisible avec instructions d'installation : section *Team E30* en tete du [README](README.md)
- [x] prototype executable sur au moins un dossier complet : `python -m vericlaim run data/sample-claim/claim.json`, `streamlit run ui/app.py`
- [x] schema de l'EvidenceStore : [vericlaim/schemas.py](vericlaim/schemas.py), compatible avec `contracts/evidence-store.schema.json` (teste)
- [x] decision avec citations verifiables : [results/example-decision.json](results/example-decision.json), validateur [vericlaim/citations.py](vericlaim/citations.py)
- [x] score de fraude et explication des signaux : [vericlaim/agents/fraud_agent.py](vericlaim/agents/fraud_agent.py), poids dans [docs/ADR.md](docs/ADR.md) (ADR-004)
- [x] cas d'erreur ou de revue humaine : 5 etats d'erreur, 10 perturbations testees ([tests/test_perturbations.py](tests/test_perturbations.py))
- [x] evaluation avec protocole et chiffres : [results/eval-report-test.md](results/eval-report-test.md), protocole ADR-005, experiences sur donnees publiques dans [results/experiments/](results/experiments/)
- [x] limites, cout, latence et risques : [docs/LIMITATIONS.md](docs/LIMITATIONS.md)
- [ ] presentation de 5 a 8 minutes
- [x] aucune donnee personnelle ni secret dans le depot (datasets dans `data/raw/`, ignore par git)

### Reponses aux questions de soutenance

- **Deterministe / probabiliste ?** Deterministe : orchestrateur, ordre de decision (ADR-001), seuils, calcul du montant, validation des citations. Probabiliste : classement BM25/dense des clauses, confiances d'extraction, modeles optionnels (CLIP, moondream, YOLO, LLM pour la reformulation). Aucun modele ne decide seul.
- **Comment l'arbitre est-il prive des pieces brutes ?** `arbitrate(store)` ne recoit que l'EvidenceStore. Le test `test_arbiter_is_blind_to_raw_files` interdit toute lecture de fichier (`open`, `Path.read_*`) et verifie que la decision est identique.
- **Comment detecter une citation inventee ?** Le niveau 1 verifie l'existence (id dans l'EvidenceStore ; clause dans le contrat ET remontee par la recherche). Le niveau 2 verifie que chaque montant et chaque date de l'explication sont soutenus. Le niveau 3 verifie la pertinence des clauses. En cas d'echec, la sortie est rejetee, avec l'etat `citation_invalid` et une revue humaine. Pour le LLM : regeneration (2 essais maximum), puis le gabarit deterministe.
- **Cas transmis obligatoirement a un humain ?** Dossier invalide, piece manquante ou illisible (C-03), contradiction materielle ou risque eleve (C-04, revue fraude), risque moyen, confiance faible, agent en etat degrade, citation invalide.
- **Mesure / non mesure ?** Mesure : exactitude decision/routage, citations, F1 revue fraude, extraction, latence, robustesse aux perturbations ; fraude tabulaire reelle (Kaggle) ; LLM et vision sur donnees publiques. Non mesure : performance sur de vrais dossiers, equite, calibration du score sur des fraudes reelles, robustesse aux injections dans les PDF.
