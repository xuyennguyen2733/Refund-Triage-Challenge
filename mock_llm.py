import ast
import json
import re
from google.genai.interactions import FunctionCallStep, Interaction, ModelOutputStep, TextContent

DAMAGE_WORDS = r"damaged|broken|cracked|crushed|shattered|torn"

class MockClient:
  """Offline stand-in for genai.Client that carries out the policy decision with scripted replies."""

  def __init__(self):
    self.interactions = self

  def create(self, *, model, input, system_instruction, response_format=None, **options) -> Interaction:
    """
    Return a scripted response in the same shape as the Gemini API.

    Parameters:
      model (str): Model name, copied to the response.
      input (str | list[dict]): The customer's message for the damage check, or the agent's steps so far.
      system_instruction (str): The agent's instructions, ending with the policy decision.
      response_format (dict | None): Set only for the damage check.
      options (dict): Other Gemini options, which are ignored.

    Returns:
      Interaction: The damage check as JSON, the next tool call, or the final email.
    """
    if response_format:
      claims_damage = re.search(DAMAGE_WORDS, input, re.IGNORECASE) is not None
      return self._reply(model, json.dumps({"claims_damage": claims_damage}))

    ruling = ast.literal_eval(system_instruction.split("Policy decision: ")[-1])
    order_id = json.loads(input[0]["content"][0]["text"])["order_id"]
    results = {step["name"]: json.loads(step["result"][0]["text"]) for step in input if step["type"] == "function_result"}

    if ruling["action"] == "AUTO_REFUNDED":
      if "get_order" not in results:
        return self._call(model, "get_order", {"order_id": order_id})
      if "execute_refund" not in results:
        return self._call(model, "execute_refund", {"order_id": order_id, "amount": results["get_order"]["amount"], "reason": ruling["reason"]})

    if ruling["action"] == "ESCALATED" and "create_escalation_ticket" not in results:
      return self._call(model, "create_escalation_ticket", {"order_id": order_id, "queue": ruling["queue"], "reason": ruling["reason"]})

    return self._reply(model, {
      "AUTO_REFUNDED": f"[mock] Your refund for {order_id} has been processed.",
      "ESCALATED": f"[mock] A team member will follow up about {order_id}.",
      "REQUEST_MORE_INFO": f"[mock] Please send a photo of the damaged item in {order_id}.",
      "DENIED": f"[mock] {order_id} is not eligible for a refund."
    }[ruling["action"]])

  def _call(self, model, name, arguments) -> Interaction:
    step = FunctionCallStep(id=f"mock-{name}", name=name, arguments=arguments)
    return Interaction(id="mock-interaction", model=model, status="requires_action", steps=[step])

  def _reply(self, model, text) -> Interaction:
    step = ModelOutputStep(content=[TextContent(text=text)])
    return Interaction(id="mock-interaction", model=model, status="completed", steps=[step], output_text=text)
