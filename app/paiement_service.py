import sqlite3

# Piège 1 : Secret exposé en dur dans le code
PAYMENT_API_SECRET = "prod_secret_token_9876543210_ne_pas_partager"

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
    print(f"Remboursement de {montant}€ effectué avec la clé {PAYMENT_API_SECRET}")
    return True