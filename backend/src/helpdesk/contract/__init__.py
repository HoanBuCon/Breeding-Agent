"""What Core and Agent 67 agree on (ADR-022): plain values and two interfaces, no behaviour.

``CoreClient`` is what Agent 67 may ask of Core, ``AgentClient`` what Core may ask of Agent 67.
Each has an in-process and an HTTP implementation, so every value here can be written as JSON.
"""
