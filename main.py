#Expense Tracker Project

expenses = [] #List of expenses in form of dictionary
print("Welcome to Expense Tracker: ")

while True:
    print("===Menu===")
    print("1.Add Expense")
    print("2.View All Expenses")
    print("3.Total Expense")
    print("4.Exit")

    choice = int(input("Enter your choice:"))

#ADD EXPENSES
    if(choice==1):
        date = input("Enter date:")
        category = input("Enter category(Food/Transportation/Entertainment etc):")
        description = input("Any more deatils:")
        amount = float(input("Enter amount:"))

        expense={
            "date":date,
            "category":category,
            "description":description,
            "amount":amount
        }

        expenses.append(expense)
        print("\n Expense is added successfully!")

#VIEW ALL EXPENSES
    if(choice==2):
        if len(expenses=0):
            print("No expense found!")
        else:
            print("===this is your expense ====")
            count = 1
            for i in expenses:
                print(f"expense num {count : } ->{i[date]},{i[category]},{i[description]},{i[amount]}")
                count=count+1

#View Total Spending
    if(choice==3):
        total = 0
        for i in expenses:
            total = total +i["amount"]

        print("\n Total Expense is=", total)


#Exit
    elif(choice==4):
        print("Thank you for using Expense Tracker!")
        break
    else:
        print("Invalid choice. Please try again.")
