"""The friendly steps people put on the canvas, and the goal templates a new project starts from.

Plain words only on the simple fields; technical names live in the "advanced" group. The web reads these through
GET /api/node-types and GET /api/templates; apps/web/tests/fixtures/workflow-registry.json is a copy kept in sync by
tests/test_m5_contracts.py (run pytest to refresh it).
"""

import itertools

from tuneflow_api.workflows.schemas import (
    Graph,
    GraphEdge,
    GraphNode,
    NodeField,
    NodeType,
    Option,
    Position,
    Template,
)

EFFORT_OPTIONS = [
    Option(value="quick", label="Quick", hint="Fastest and cheapest. Good for a first try."),
    Option(value="standard", label="Standard", hint="A good balance for most projects."),
    Option(value="thorough", label="Thorough", hint="Learns more carefully. Takes longer and costs more."),
]

NODE_TYPES: list[NodeType] = [
    NodeType(
        type="data", category="data", label="Your training data", icon="IconFiles", required=True, order=0,
        help="The examples your AI learns from. Make them from your documents, or use a file you already have.",
        fields=[
            NodeField(key="dataset_id", label="Training file", kind="dataset",
                      help="Pick a training file, or make one from your documents."),
        ],
    ),
    NodeType(
        type="brain", category="brain", label="Choose a brain", icon="IconBrain", required=True, order=1,
        help="The AI model you start from. Auto picks one that fits your data and budget.",
        fields=[
            NodeField(key="model_id", label="Brain", kind="model", default="auto", auto_allowed=True,
                      help="Bigger brains give better answers but cost more."),
        ],
    ),
    NodeType(
        type="teach", category="teach", label="Teach", icon="IconSchool", required=True, order=2,
        help="Your AI practises on the examples until it answers the way they do.",
        fields=[
            NodeField(key="style", label="What to learn", kind="select", default="facts", options=[
                Option(value="facts", label="Learn facts & answers",
                       hint="Learn to answer like your examples."),
                Option(value="preference", label="Prefer better answers",
                       hint="Learn from pairs of a better and a worse answer."),
            ]),
            NodeField(key="effort", label="How carefully", kind="slider", default="standard",
                      options=EFFORT_OPTIONS),
            NodeField(key="method", label="Training method", kind="select", group="advanced", auto_allowed=True,
                      help="QLoRA uses less GPU memory; LoRA is a little more accurate on bigger GPUs.",
                      options=[Option(value="qlora", label="QLoRA (4-bit)"), Option(value="lora", label="LoRA (16-bit)")]),
            NodeField(key="epochs", label="Epochs", kind="number", group="advanced", auto_allowed=True,
                      min=0.5, max=10, step=0.5, help="How many times the AI goes through all the examples."),
            NodeField(key="learning_rate", label="Learning rate", kind="number", group="advanced",
                      auto_allowed=True, min=0.000001, max=0.001, step=0.00001),
            NodeField(key="lora_rank", label="LoRA rank", kind="number", group="advanced", auto_allowed=True,
                      min=4, max=128, step=4),
            NodeField(key="max_seq_len", label="Max sequence length", kind="number", group="advanced",
                      auto_allowed=True, min=512, max=8192, step=512, unit="tokens"),
        ],
    ),
    NodeType(
        type="compute", category="compute", label="Budget & computer", icon="IconCpu", required=True,
        order=3, help="How much this training may spend. We rent a strong computer for it and give it back when done.",
        fields=[
            NodeField(key="max_spend_usd", label="Most this training may spend", kind="money", default=None,
                      min=0.5, step=0.5, unit="$", auto_allowed=True,
                      help="Training stops before it spends more than this. Auto uses your team's limit."),
            NodeField(key="speed", label="Prefer", kind="select", default="cheapest", options=[
                Option(value="cheapest", label="Cheapest", hint="The lowest total price."),
                Option(value="balanced", label="Balanced", hint="A little more money to finish sooner."),
                Option(value="fastest", label="Fastest", hint="Finish as soon as possible."),
            ]),
            NodeField(key="allow_interruptible", label="Allow cheaper computers that can be taken back",
                      kind="toggle", default=False, group="advanced",
                      help="Costs less. If the computer is taken back, training saves its progress and continues "
                           "on another one."),
        ],
    ),
    NodeType(
        type="check", category="check", label="Check quality", icon="IconChecklist", required=False, order=4,
        help="Asks your test questions before and after training so you can compare the answers.",
        fields=[
            NodeField(key="compare", label="Compare before and after", kind="toggle", default=True),
        ],
    ),
    NodeType(
        type="save_hf", category="save", label="Save to Hugging Face", icon="IconCloudUpload", required=False,
        order=5, help="Keeps your trained AI in a private Hugging Face repository.",
        fields=[
            NodeField(key="repo", label="Repository", kind="text", placeholder="your-name/my-support-ai",
                      help="Where to save it, as owner/name."),
        ],
    ),
    NodeType(
        type="save_gguf", category="save", label="Make it run on my computer", icon="IconDeviceLaptop",
        required=False, order=5, help="Makes a file you can open in Ollama or LM Studio.",
        fields=[
            NodeField(key="quant", label="Size", kind="select", default=None, auto_allowed=True, options=[
                Option(value="q4_k_m", label="Small", hint="Fits most laptops."),
                Option(value="q5_k_m", label="Medium", hint="A bit better, a bit bigger."),
                Option(value="q8_0", label="Large", hint="Best quality, needs more memory."),
            ]),
        ],
    ),
]

NODE_TYPE_BY_ID = {t.type: t for t in NODE_TYPES}
X_STEP, Y = 280.0, 120.0


def pipeline(*steps: tuple[str, dict]) -> Graph:
    """A left-to-right graph of the given steps, each connected to the next."""
    nodes = [GraphNode(id=f"n{i + 1}", type=t, position=Position(x=i * X_STEP, y=Y), config=c)
             for i, (t, c) in enumerate(steps)]
    edges = [GraphEdge(id=f"e{a.id}-{b.id}", source=a.id, target=b.id) for a, b in itertools.pairwise(nodes)]
    return Graph(nodes=nodes, edges=edges)


def _standard(effort: str = "standard", style: str = "facts") -> Graph:
    return pipeline(("data", {}), ("brain", {"model_id": "auto"}), ("teach", {"style": style, "effort": effort}),
                    ("compute", {"speed": "cheapest"}), ("check", {"compare": True}), ("save_gguf", {}))


TEMPLATES: list[Template] = [
    Template(id="answer_questions", label="Answer questions about my documents", icon="IconMessageQuestion",
             hint="Your AI learns the facts in your files and answers questions about them.", graph=_standard()),
    Template(id="brand_voice", label="Talk in my brand's style", icon="IconSpeakerphone",
             hint="Your AI writes and replies the way your company does.", graph=_standard(effort="thorough")),
    Template(id="support_bot", label="Customer support", icon="IconHeadset",
             hint="Your AI helps customers the way your best support person would.", graph=_standard()),
    Template(id="extract_classify", label="Sort or pull out information", icon="IconFilter",
             hint="Your AI puts text into categories or picks out details.", graph=_standard(effort="quick")),
    Template(id="custom", label="Something else", icon="IconSparkles",
             hint="Start with the basic steps and set them up yourself.",
             graph=pipeline(("data", {}), ("brain", {"model_id": "auto"}), ("teach", {}), ("compute", {}))),
]
