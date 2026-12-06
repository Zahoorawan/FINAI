# Trained models (not in git)

`categoriser/` holds the categoriser's text model. Create it with

```powershell
cd backend
python -m finai.cli train-categoriser            # TF-IDF + logistic regression (default)
python -m finai.cli train-categoriser --kind setfit   # needs requirements-ml.txt
```

The app works without it: the categoriser then uses merchants, keywords and rules only.
