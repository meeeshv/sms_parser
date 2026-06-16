# Incremental Universal Model Training - Usage Guide

## Overview
This system maintains **ONE universal model** that continuously improves as you add new users.

---

## Initial Training (First Time)

Train on all current users (13 users):

```bash
python3 train_incremental_model.py
```

This creates:
- `models/universal_bank_classifier.pkl` - The universal model
- `models/training_history.pkl` - Tracks improvement over time

---

## Adding New Users (Incremental Training)

When you get a **new user**, add them and retrain:

```bash
python3 train_incremental_model.py /path/to/new_user.csv
```

The script will:
1. ✅ Load all previous training data (13 users)
2. ✅ Add the new user's data
3. ✅ Retrain the **same universal model** on ALL data (14 users now)
4. ✅ Show improvement: previous vs current accuracy
5. ✅ Update training history

---

## After Hyperparameter Tuning

Once `tune_hyperparameters.py` completes:

1. **Copy best parameters** from `hyperparameter_tuning_report.txt`
2. **Update** `train_incremental_model.py` (line 21):

```python
BEST_HYPERPARAMETERS = {
    'n_estimators': 300,      # ← Use values from report
    'max_depth': 10,
    'learning_rate': 0.05,
    'subsample': 0.9,
    'colsample_bytree': 0.8,
    # ... etc
}
```

3. **Retrain** with optimized parameters:

```bash
python3 train_incremental_model.py
```

---

## Workflow for Production

### **Step 1: Initial Setup**
```bash
# Run hyperparameter tuning (once)
python3 tune_hyperparameters.py  # ~30 min

# Update best params in train_incremental_model.py

# Train initial model
python3 train_incremental_model.py
```

### **Step 2: Adding User #14**
```bash
python3 train_incremental_model.py /path/to/user14.csv
```

Output:
```
📊 Training History:
   Total users trained: 13
   Last training: 2026-02-12 11:30:45
   Last accuracy: 100.00%

📂 Adding new user from: /path/to/user14.csv
   Combined dataset: 850,000 transactions from 14 users

🤖 Training universal model...
   Test accuracy: 100.00%

📈 Model Improvement:
   Previous accuracy: 100.00%
   Current accuracy: 100.00%
   Change: +0.00%

✅ Universal model trained on 14 users
```

### **Step 3: Adding User #15**
```bash
python3 train_incremental_model.py /path/to/user15.csv
```

And so on... The model keeps getting better!

---

## Training History

Check `models/training_history.pkl` to see:
- All users trained on
- Accuracy progression (each training run)
- Total transactions over time

---

## Key Benefits

✅ **One Model**: Always use `models/universal_bank_classifier.pkl`  
✅ **Continuous Improvement**: Each new user makes it better  
✅ **Optimized**: Uses best hyperparameters from tuning  
✅ **Track Progress**: See accuracy improvements over time  
✅ **No Manual Work**: Just run the script with new user CSV

---

## Summary

**For new users:**
```bash
# Add user and retrain
python3 train_incremental_model.py new_user.csv

# Analyze with updated model
python3 bank_analyzer_hybrid.py
```

The universal model gets smarter with each user! 🚀
