"""Aether MD Forge Stage-0 engine. Author: Eloquent (@mjeanhudson-dev)."""
import warnings

# ast.parse on dropped files can warn about escapes in their own source; that is not our diagnostic.
warnings.filterwarnings("ignore", category=SyntaxWarning)
