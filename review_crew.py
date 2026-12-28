import os
import sys
from crewai import Agent, Task, Crew, Process, LLM
from langfuse import get_client
from openinference.instrumentation.crewai import CrewAIInstrumentor
from openinference.instrumentation.openai import OpenAIInstrumentor


# Initialisation de l'observabilité
langfuse = get_client()
CrewAIInstrumentor().instrument(skip_dep_check=True)
OpenAIInstrumentor().instrument()

# On force un modèle rapide pour éviter les temps morts pendant la démo
fast_llm = LLM(model="openai/gpt-4o-mini", temperature=0.2)

def run_review(diff_content: str) -> str:
    # 1. Définition des agents
    security_agent = Agent(
        role="Analyste Sécurité Applicative",
        goal="Repérer les failles de sécurité évidentes et les secrets exposés dans le code.",
        backstory="Tu es un expert en cybersécurité concis. Tu vas droit au but.",
        llm=fast_llm,
        verbose=False
    )

    quality_agent = Agent(
        role="Lead Developer",
        goal="Vérifier la lisibilité, les bonnes pratiques et suggérer une amélioration claire.",
        backstory="Tu es un développeur senior bienveillant qui rédige des revues de PR courtes en Markdown.",
        llm=fast_llm,
        verbose=False
    )

    # 2. Définition des tâches
    security_task = Task(
        description=f"Analyse ce git diff et liste uniquement les problèmes de sécurité critiques (s'il n'y en a pas, dis-le en une phrase) :\n\n{diff_content}",
        expected_output="Liste à puces courte des risques de sécurité.",
        agent=security_agent
    )

    review_task = Task(
        description=f"En te basant sur l'analyse de sécurité et ce git diff, rédige un commentaire de Pull Request en français (max 150 mots) avec des emojis pour le rendre visuel :\n\n{diff_content}",
        expected_output="Un commentaire Markdown prêt à être posté sur GitHub.",
        agent=quality_agent,
        context=[security_task]
    )

    # 3. Exécution séquentielle
    crew = Crew(
        agents=[security_agent, quality_agent],
        tasks=[security_task, review_task],
        process=Process.sequential
    )

    result = crew.kickoff()
    return str(result)

if __name__ == "__main__":
    # Lecture du diff passé en argument ou via un fichier
    with open("pr.diff", "r", encoding="utf-8") as f:
        diff = f.read()
    
    # On limite la taille du diff pour la démo
    review_output = run_review(diff[:6000])
    
    with open("review_output.md", "w", encoding="utf-8") as f:
        f.write(review_output)