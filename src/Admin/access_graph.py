"""Draws who can search whose files and saved chats, for the admin page (admin.py)."""
from streamlit_agraph import Config, Edge, Node, agraph

ROW = 90            # distance between two people, in pixels
COLUMN = 330        # distance between the people and their files or chats
KINDS = {"files": (-COLUMN, "#0d9488"), "chats": (COLUMN, "#d97706")}
OWN = "#94a3a0"     # readable on the light and the dark theme, like the white names in color
MAX_HEIGHT = 700    # a larger graph is zoomed out to fit


def _node(node_id, **options):
    node = Node(id=node_id, **options)
    # The component shows the title as HTML, and it would hold a name that people choose
    # themselves when they sign up.
    node.title = None
    return node


def show(names, rules, selected):
    """People are in the middle, their files on the left and their chats on the right.
    Returns the person that was clicked (also through their files or chats), or None."""
    nodes, edges, owner_of = [], [], {}
    for row, name in enumerate(names):
        person = f"user:{name}"
        owner_of[person] = name
        nodes.append(_node(person, label=name, x=0, y=row * ROW, shape="ellipse",
                           color="#312e81" if name == selected else "#6366f1",
                           font={"color": "#ffffff", "size": 20 if name == selected else 14}))
        for kind, (x, color) in KINDS.items():
            owner_of[f"{kind}:{name}"] = name
            nodes.append(_node(f"{kind}:{name}", label=f"{name}'s {kind}", x=x, y=row * ROW,
                               shape="box", color=color, font={"color": "#ffffff"}))
            edges.append(Edge(person, f"{kind}:{name}", color=OWN, dashes=True,
                              arrows={"to": False}))
            for owner in rules.get(name, {}).get(kind, []):
                if owner in names and owner != name:
                    edges.append(Edge(person, f"{kind}:{owner}", color=color,
                                      width=4 if name == selected else 2))

    config = Config(height=min(MAX_HEIGHT, 60 + ROW * len(names)), physics=False,
                    interaction={"dragNodes": False, "zoomView": False})
    config.width = "100%"
    config.groups = {}      # the package sends null, which its graph library reports as an error
    config.edges = {"arrows": {"to": True}, "smooth": False}
    return owner_of.get(agraph(nodes=nodes, edges=edges, config=config))
