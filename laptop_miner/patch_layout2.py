import re

with open("laptop_gui.py", "r") as f:
    html = f.read()

# Split before the old Sliding Full-Screen Configuration Modal
parts = html.split('    <!-- Sliding Full-Screen Configuration Modal -->')

# We only want to keep the first part, but we need to keep the python code at the bottom!
if len(parts) > 1:
    old_modal_and_rest = parts[1]
    
    # Let's find the closing tag for the HTML block
    # The python code starts after '"""'
    python_code_parts = old_modal_and_rest.split('"""', 1)
    
    if len(python_code_parts) > 1:
        new_html = parts[0] + '</div>\n</body>\n</html>\n"""' + python_code_parts[1]
        
        with open("laptop_gui.py", "w") as f:
            f.write(new_html)
        print("Success")
    else:
        print("Failed to find end of HTML")

