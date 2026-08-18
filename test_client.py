import httpx

SERVER_URL = "http://localhost:8000" 
"""
WRITE PROMPTS:

user: jamie height: 5.7 snowboard: Burton Custom favorite_mountain: Whistler skill: intermediate

user: taylor
height: 6.1
snowboard: Lib Tech Orca
favorite_mountain: Jackson Hole
skill: pro

user: sam
height: 5.4
snowboard: Rome Mechanic
favorite_mountain: Big Bear
skill: beginner

user: casey
height: 5.9
snowboard: GNU Riders Choice
favorite_mountain: Mammoth Mountain
skill: amateur

"""


def terminal_listener():
    """
    This runs in the background in order so the server listens to the terminal. That way
    the terminal acts like a client.
    """
    while True:
        try:
            cmd = input("\nPlease select the following operations: write | read | read_all | quit ").strip()

            if cmd == "read_all": 
                res = httpx.get(f"{SERVER_URL}/read_all")
                print("Current Snowboarders Invenotry:", res.json())

            elif cmd == "read":
                user = input("user: ").strip()
                res = httpx.get(f"{SERVER_URL}/read", params={"user": user})
                print(res.json())
        
            elif cmd == "write":
                user = input("user: ").strip()
                height = float(input("height: ").strip())
                snowboard = input("snowboard: ").strip()
                favorite_mountain = input("favorite_mountain: ").strip()
                skill = input("skill (beginner | intermediate | amateur | pro): ").strip()

                res = httpx.post(
                    f"{SERVER_URL}/write",
                    params={"user": user},
                    json={
                        "height": height,
                        "snowboard": snowboard,
                        "favorite_mountain": favorite_mountain,
                        "skill": skill,
                        }
                    )
                print(res.json())

            elif cmd == "quit":
                print("Exiting Client")
                break


        except httpx.ConnectError:
            print("Could not reach server. Either server or database is down")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    terminal_listener()