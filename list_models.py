from evren_client import get_evren_model, list_evren_models


print(f"Configured EVREN model/router: {get_evren_model()}")
for model_id in list_evren_models():
    print(model_id)
