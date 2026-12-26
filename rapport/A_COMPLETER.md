# Éléments à compléter

Les champs à remplir sont surlignés en jaune dans `Rapport_PFA_UrbanFlow.docx`.

## Champs surlignés

| N° | Emplacement | À fournir |
|---|---|---|
| 1 | Dédicaces | Dédicaces personnelles de chaque étudiant |
| 2 | Chapitre 4, section 4.5 | Captures du tableau de bord décisionnel, avec 2 à 3 lignes de commentaire par écran |
| 3 | Chapitre 4, tableau 16 | MAE du modèle GBT sur la période de test (18 au 31 mars 2024) |
| 4 | Chapitre 4, tableau 16 | RMSE du modèle GBT sur la même période |
| 5 | Chapitre 4, section 5.5 | Hyperparamètres, importance des variables, capture MLflow, comparaison prévision et réalité |

Référence à dépasser : MAE 3,78 et RMSE 12,64 (même heure, une semaine plus tôt).

## À relire

- Remerciements : texte court à personnaliser.
- Tableau 3 (planning) : répartition par semaine proposée, à confirmer.
- Une fois le modèle et le tableau de bord développés, mettre à jour les passages qui les disent « à réaliser » : introduction du chapitre 1 (tableau 2), cas d'utilisation (tableau 7, figure 3), figure 13, tableau 11, section 5.6, conclusions.

## Après modification

- Dans Word : Ctrl+A puis F9 pour mettre à jour les tables, les numéros et les renvois.
- `build_report.py` recrée le DOCX à partir de `contenu/` et **écrase les modifications faites dans Word**. Choisir l'une des deux méthodes : modifier le DOCX, ou modifier `contenu/` puis reconstruire.
