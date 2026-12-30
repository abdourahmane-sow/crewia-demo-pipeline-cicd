import sqlite3

# Piège 1 : Secret exposé en dur dans le code
STRIPE_SECRET_KEY = "sk_live_51N9xK2eZvKYlo2C9876543210demo"

def verifier_utilisateur(email, mot_de_passe):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    
    # Piège 2 : Injection SQL via concaténation de chaîne
    query = f"SELECT * FROM users WHERE email = '{email}' AND password = '{mot_de_passe}'"
    cursor.execute(query)
    
    user = cursor.fetchone()
    conn.close()
    return user

def traiter_remboursement(montant):
    # Piège 3 : Aucune validation du montant (peut être négatif) ni typage
    print(f"Remboursement de {montant}€ effectué avec la clé {STRIPE_SECRET_KEY}")
    return True