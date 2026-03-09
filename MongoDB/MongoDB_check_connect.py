from pymongo import MongoClient
from pymongo.server_api import ServerApi

uri = "mongodb+srv://SmartElevator:SmartElevator@smartelevatormanagement.clbn8hz.mongodb.net/?appName=SmartElevatorManagement"

Database = "ElevatorManagement2"
CL_Alert = "Alert"
CL_Behavior = "Behavior"
CL_Elevator = "Elevator"
CL_Personnel = "Personnel"
CL_Strange_objects = "Strange_Objects"

client = MongoClient(uri, server_api=ServerApi('1'))
db = client[Database]
def get_collection(collection_name):
    return db[collection_name]
client.admin.command("ping")
print("Connected to MongoDB Atlas!")