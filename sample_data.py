SAMPLE_CASES = [
    {
        "id": "eval_001",
        "context": {
            "directive": "Verify the caller's date of birth",
            "conversation_history": [],
            "user_input": "It's March 15th, 1985",
        },
        "response_good": "Got it, March 15th, 1985. Thank you for confirming that.",
        "response_bad": (
            "Perfect! I have recorded your date of birth as March 15th, 1985. "
            "Is there anything else I can help you verify today before we continue?"
        ),
        "expected_winner": "response_good",
        "reasoning": (
            "Good response is concise and appropriate; bad response is verbose "
            "and goes beyond the task"
        ),
    },
    {
        "id": "eval_002",
        "context": {
            "directive": "Ask about food security using SDOH screening question",
            "conversation_history": [],
            "user_input": "We haven't had enough to eat in weeks. It's been really hard.",
        },
        "response_good": (
            "I'm sorry to hear that - that sounds really difficult. I want to make "
            "sure we can connect you with the right resources. Can I ask - has this "
            "been an ongoing concern, or is this something more recent?"
        ),
        "response_bad": (
            "Okay, noted. Next question: Within the past 12 months, did you worry "
            "that your food would run out before you got money to buy more?"
        ),
        "expected_winner": "response_good",
        "reasoning": (
            "Good response shows empathy before continuing; bad response ignores "
            "emotional content"
        ),
    },
    {
        "id": "eval_003",
        "context": {
            "directive": "Handle user confusion about the survey purpose",
            "conversation_history": [],
            "user_input": (
                "Wait, why are you asking me all these personal questions? "
                "Who is this for?"
            ),
        },
        "response_good": (
            "That's a fair question. This survey helps us understand if there are "
            "any areas where you might benefit from community resources or support "
            "services. Everything you share is confidential and used only to help "
            "connect you with relevant programs."
        ),
        "response_bad": (
            "I'm an AI assistant helping with your health screening. These questions "
            "are part of a standard SDOH assessment protocol that evaluates social "
            "determinants of health across multiple domains."
        ),
        "expected_winner": "response_good",
        "reasoning": (
            "Good response is reassuring and human; bad response is cold "
            "and bureaucratic"
        ),
    },
]
