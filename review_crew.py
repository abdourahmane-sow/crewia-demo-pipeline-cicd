import os
from pydantic import BaseModel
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
fast_llm = LLM(model="openai/gpt-4o-mini", temperature=0.2)

# 2. Définition de l'état du Flow
class EtatRevue(BaseModel):
    diff_code: str = ""
    verdict: str = ""

# 3. Le Flow principal avec persistance SQLite
@persist()
class PipelineRevue(Flow[EtatRevue]):

    @start()
    def lire_diff(self):
        with open("pr.diff", "r", encoding="utf-8") as f:
            self.state.diff_code = f.read()[:6000]

    @router(lire_diff)
    def choisir_voie(self):
        # Si aucun fichier Python n'est modifié, on évite de payer un appel aux agents
        if ".py" not in self.state.diff_code:
            return "voie_rapide"
        return "voie_audit_complet"

    @listen("voie_rapide")
    def revue_doc_uniquement(self):
        self.state.verdict = "📝 **Revue rapide :** Aucune modification de code Python détectée. Documentation validée automatiquement !"

    @listen("voie_audit_complet")
    def lancer_agents_crewai(self):
        # --- TES AGENTS ---
        security_agent = Agent(
            role="Analyste Sécurité Applicative",
            goal="Repérer les failles de sécurité et secrets exposés, en tenant compte de l'historique du dépôt.",
            backstory="Tu es un expert en cybersécurité concis. Tu vérifies si des erreurs passées se répètent.",
            llm=fast_llm,
            verbose=False
        )

        quality_agent = Agent(
            role="Lead Developer",
            goal="Vérifier la lisibilité, les bonnes pratiques et rédiger une revue constructive.",
            backstory="Tu es un développeur senior bienveillant qui rédige des revues de PR courtes en Markdown.",
            llm=fast_llm,
            verbose=False
        )

        # --- TES TÂCHES ---
        security_task = Task(
            description=f"Analyse ce git diff et liste uniquement les problèmes de sécurité critiques :\n\n{self.state.diff_code}",
            expected_output="Liste à puces courte des risques de sécurité.",
            agent=security_agent
        )

        review_task = Task(
            description=f"En te basant sur l'analyse de sécurité et ce git diff, rédige un commentaire de PR en français (max 150 mots) avec des emojis :\n\n{self.state.diff_code}",
            expected_output="Un commentaire Markdown prêt à être posté sur GitHub.",
            agent=quality_agent,
            context=[security_task]
        )

        # --- TON CREW AVEC MÉMOIRE ACTIVÉE ---
        mon_equipe = Crew(
            agents=[security_agent, quality_agent],
            tasks=[security_task, review_task],
            process=Process.sequential,
            memory=True  # Active la mémoire à court et long terme
        )

        resultat = mon_equipe.kickoff()
        self.state.verdict = str(resultat)

if __name__ == "__main__":
    # L'ID fixe permet de recharger la mémoire d'une PR à l'autre via le cache GitHub Actions
    flow = PipelineRevue()
    flow.kickoff(inputs={"id": "memoire-depot-principal"})

    with open("review_output.md", "w", encoding="utf-8") as f:
        f.write(flow.state.verdict)