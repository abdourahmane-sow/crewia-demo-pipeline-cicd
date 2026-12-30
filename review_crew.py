import json
import os
from pydantic import BaseModel, Field
from crewai import Agent, Task, Crew, Process, LLM
from crewai.flow.flow import Flow, listen, router, start
from crewai.flow.persistence import persist
from langfuse import get_client
from openinference.instrumentation.crewai import CrewAIInstrumentor
from openinference.instrumentation.openai import OpenAIInstrumentor


# 1. Observabilité Langfuse
langfuse = get_client()
CrewAIInstrumentor().instrument(skip_dep_check=True)
OpenAIInstrumentor().instrument()

# Modèle rapide pour la démo
fast_llm = LLM(model="openai/gpt-4o-mini", temperature=0.1)

# 2. Définition de l'état du Flow
class CommentaireLigne(BaseModel):
    path: str = Field(description="Chemin exact du fichier (ex: app/paiement_service.py)")
    line: int = Field(description="Numéro de la ligne modifiée ou ajoutée (visible après le + dans le diff)")
    body: str = Field(description="Commentaire court et actionnable en français avec un emoji")

class RapportRevueInline(BaseModel):
    resume_global: str = Field(description="Résumé général de la PR en 2 phrases")
    commentaires: list[CommentaireLigne] = Field(description="Liste des commentaires sur des lignes précises")

class EtatRevue(BaseModel):
    diff_code: str = ""
    resultat_json: dict = {}

# 3. Le Flow principal avec persistance SQLite
@persist()
class PipelineRevue(Flow[EtatRevue]):

    @start()
    def lire_diff(self):
        with open("pr.diff", "r", encoding="utf-8") as f:
            self.state.diff_code = f.read()[:6000]

    @router(lire_diff)
    def choisir_voie(self):
        return "voie_rapide" if ".py" not in self.state.diff_code else "voie_audit_complet"

    @listen("voie_rapide")
    def revue_doc_uniquement(self):
        self.state.resultat_json = {
            "body": "📝 **Revue rapide :** Documentation validée automatiquement !",
            "event": "COMMENT",
            "comments": []
        }

    @listen("voie_audit_complet")
    def lancer_agents_crewai(self):
        # --- TES AGENTS ---
        security_agent = Agent(
            role="Ingénieur AppSec & Audit de Code",
            goal=(
                "Identifier uniquement les vulnérabilités critiques (OWASP Top 10, secrets codés en dur, "
                "injections SQL/Commandes, failles d'authentification) avec le chemin exact du fichier "
                "et le numéro de ligne précis du nouveau fichier."
            ),
            backstory=(
                "Tu es un auditeur AppSec pragmatique avec 10 ans d'expérience en revue de code Python. "
                "Tu ignores les détails cosmétiques et te concentres uniquement sur les risques réels en production. "
                "Tu sais lire parfaitement les en-têtes '@@ -a,b +c,d @@' d'un git diff pour calculer le numéro de ligne exact."
            ),
            llm=fast_llm,
            verbose=False
        )

        quality_agent = Agent(
            role="Lead Developer",
            goal=(
                "Transformer l'audit de sécurité et l'analyse du diff en commentaires de Pull Request "
                "concis, bienveillants et directement actionnables avec des suggestions de code prêtes à commiter."
            ),
            backstory=(
                "Tu es un Staff Engineer reconnu pour la clarté de tes revues de code. "
                "Tu ne fais jamais de reproches : tu expliques brièvement le 'pourquoi' du risque et tu proposes "
                "immédiatement le code corrigé. Tu vérifies systématiquement l'historique du dépôt pour signaler "
                "si une erreur déjà vue dans une PR précédente se répète."
            ),
            llm=fast_llm,
            verbose=False
        )

        # --- TES TÂCHES ---
        security_task = Task(
            description=(
                "Analyse le git diff ci-dessous.\n"
                "Règles strictes :\n"
                "1. Ne signale que les failles avérées (secrets, injections, absence de validation critique).\n"
                "2. Calcule le numéro de ligne exact dans le NOUVEAU fichier en te basant sur les marqueurs '@@ -x,y +ligne_depart,z @@' et en comptant uniquement les lignes commençant par ' ' (contexte) ou '+' (ajoutées).\n"
                "3. Ignore les lignes supprimées commençant par '-'.\n\n"
                f"Git diff :\n{self.state.diff_code}"
            ),
            expected_output="Liste structurée des vulnérabilités avec : fichier, numéro de ligne exact dans le nouveau fichier, gravité et explication technique.",
            agent=security_agent
        )

        review_task = Task(
            description=(
                "À partir de l'audit de sécurité et du git diff ci-dessous, rédige la revue de code finale en français.\n"
                "Consignes de rédaction :\n"
                "- Le 'resume_global' doit faire 2 à 3 phrases maximum avec un ton constructif.\n"
                "- Pour chaque commentaire dans 'commentaires' :\n"
                "  * 'path' : chemin exact sans préfixe 'a/' ou 'b/' (ex: app/paiement_service.py).\n"
                "  * 'line' : numéro de ligne exact côté nouveau fichier (doit obligatoirement faire partie des lignes visibles dans le diff).\n"
                "  * 'body' : commence par un emoji de gravité (🚨 Sécurité ou 💡 Qualité), explique le problème en 1 phrase, puis ajoute un bloc GitHub ```suggestion contenant le code corrigé pour cette ligne.\n\n"
                f"Git diff :\n{self.state.diff_code}"
            ),
            expected_output="Un objet JSON conforme au schéma RapportRevueInline avec des blocs ```suggestion valides.",
            agent=quality_agent,
            context=[security_task],
            output_pydantic=RapportRevueInline
        )

        mon_equipe = Crew(
            agents=[security_agent, quality_agent],
            tasks=[security_task, review_task],
            process=Process.sequential,
            memory=True
        )

        resultat = mon_equipe.kickoff()
        rapport: RapportRevueInline = resultat.pydantic

        # Format attendu par l'API GitHub Pull Request Reviews
        self.state.resultat_json = {
            "body": f"🤖 **Revue Automatisée CrewAI**\n\n{rapport.resume_global}",
            "event": "COMMENT",
            "comments": [c.model_dump() for c in rapport.commentaires]
        }

if __name__ == "__main__":
    flow = PipelineRevue()
    flow.kickoff(inputs={"id": "memoire-depot-principal"})

    with open("review_payload.json", "w", encoding="utf-8") as f:
        json.dump(flow.state.resultat_json, f, ensure_ascii=False, indent=2)
