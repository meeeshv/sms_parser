"""Debug: check what flags Freo promos vs real salary SMS get"""
import sys
sys.path.insert(0, '.')
from test_sms_features import classify_sms

test_sms = [
    'Hi ADITYA, Final Reminder! Your Rs.90,000 Freo Credit awaits -at just Rs.3,750/month. Complete your application now! a1.Freo.in/0jzRPQp',
    'Hi ADITYA, Celebrate now! Your credit score has won you Rs.30,000 Freo Credit! At Just Rs.2,500/month for 12 months. Apply now a1.Freo.in/JkAKlWZ',
    'An amount of INR 40,000.00 has been CREDITED to your A/c No XX3302 on 10/05/2024.Total Avail.bal INR 42,691.64.- Canara Bank',
    'Rs.13000.00 credited to a/c *6356 on 04/11/2024 by a/c linked to VPA 9027904290-2@ybl (UPI Ref no 697305060955)',
]

for sms in test_sms:
    f = classify_sms(sms)
    print(f"is_credit={f['is_credit']} has_txn={f['has_txn']} has_promo={f['has_promo']} has_emi={f['has_emi']} amount={f['amount']}")
    print(f"  >> {sms[:90]}")
    print()
