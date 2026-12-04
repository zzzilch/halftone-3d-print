#!/usr/bin/env python3
import os
import sys
from PIL import Image

def image_to_scad(
    input_path,
    output_path,
    out_width,
    out_height,
    pixel_size,
    base_thickness,
    max_column_height
):
    """
    1) Loads image from input_path
    2) Converts to grayscale (L mode)
    3) Resizes to (out_width x out_height)
    4) Generates a .scad file at output_path
       which contains a thin base plus columns
       for each pixel. The darker the pixel,
       the taller the column.

    - out_width, out_height: the resolution in pixels to downsample to
    - pixel_size: how many mm each 'pixel' is in X and Y
    - base_thickness: thickness of the base in mm
    - max_column_height: height for the darkest pixel (0..255 => 0..max_column_height)
    """

    # --- 1) Load and convert image ---
    img = Image.open(input_path).convert("L")  # L = grayscale
    img.save("GrayScale.jpg")
    # --- 2) Resize ---
    img = img.resize((out_width, out_height))

    img.save("output.jpg")

    # --- Prepare SVG file ---
    # Overall SVG can be scaled up so squares are visible.
    svg_width  = out_width  * pixel_size
    svg_height = out_height * pixel_size

    svg_header = (
        f"<svg width='{svg_width}' height='{svg_height}' "
        f"viewBox='0 0 {svg_width} {svg_height}' "
        f"xmlns='http://www.w3.org/2000/svg'>\n"
    )

    nullZone = 5
    minDarkness = 0.15

    # --- Step 3 & 4: Convert each pixel to a square (halftone) ---
    # Typically, blacker pixel => bigger shape. 
    # We’ll set shape size ~ (255 - pixel_value), so black (0) => large shape.
    squares = []
    for y in range(out_height):
        for x in range(out_width):
            gray_val = img.getpixel((x, y))        # 0 (black) to 255 (white)
#            darkness = (255 - gray_val) / 255.0    # 0.0 (white) to 1.0 (black)
            darkness = (255 + nullZone  - gray_val) / (255.0 + 2*nullZone)    # 0.0 (white) to 1.0 (black)
            
            if darkness > minDarkness:
                # Scale the darkness to the maximum possible square
                # You can define a min_size if you don't want pure white to vanish.
                side = darkness * pixel_size

                # If side=0, you could skip writing a rect to keep the file smaller
                if side > 0:
                    # Position the square so that it’s centered in the grid cell
                    # The top-left of the cell is (x*pixel_size, y*pixel_size).
                    offset = (pixel_size - side) / 2.0
                    rect_x = x * pixel_size + offset
                    rect_y = y * pixel_size + offset

                    rect_element = (
                        f"<rect x='{rect_x:.2f}' y='{rect_y:.2f}' "
                        f"width='{side:.2f}' height='{side:.2f}' fill='black' />"
                    )
                    squares.append(rect_element)

    svg_footer = "</svg>\n"


    # --- Step 5: Write out the SVG ---
    with open("output.svg", "w") as f:
        f.write(svg_header)
        for rect in squares:
            f.write(rect + "\n")
        f.write(svg_footer)



#    return


    # We'll store lines of OpenSCAD code in a list

    tile_size=30

    tile_x = 0

    while tile_x * tile_size < out_width:
        tile_y = 0
        while tile_y * tile_size < out_height:
            scad_lines = []
            scad_lines.append("module pixel_halftone_model() {")

            # --- 3a) Create the base ---
            scad_lines.append(f"""
            // Base
            cube([{tile_size * pixel_size}, {tile_size * pixel_size}, {base_thickness}]);
            """)


            # --- 3b) Create columns for each pixel ---
            y=0
            while y < tile_size and  tile_y*tile_size + y < out_height :
                x=0
                while x < tile_size and  tile_x*tile_size + x < out_width :
                    gray_val = img.getpixel((tile_x*tile_size+ x, tile_y*tile_size + y))  # 0=black, 255=white
        #            darkness = (255 - gray_val) / 255.0  # 0=white..1=black
                    darkness = (255 + nullZone  - gray_val) / (255.0 + 2*nullZone)    # 0.0 (white) to 1.0 (black)

                    if darkness > minDarkness:
                        col_height = darkness * max_column_height
                        pos_x = (x * pixel_size) + (pixel_size - col_height)/2
                        # optional: flip y so top-left remains top-left in the final geometry
                        pos_y = ((tile_size - 1 - y) * pixel_size) + (pixel_size - col_height)/2
                        pos_z = base_thickness

                        scad_lines.append(f"""
            translate([{pos_x}, {pos_y}, {pos_z}])
                cube([{col_height}, {col_height}, {col_height}]);
                        """)
                    x+=1
                y+=1

            scad_lines.append("} // end module")
            scad_lines.append("pixel_halftone_model();")


            file_name_base = f"output_{tile_x}_{tile_y}"

            # --- 4) Write SCAD ---
            with open(f"{file_name_base}.scad", "w") as f:
                f.write("\n".join(scad_lines))
            
            os.system(f"openscad -o output{file_name_base}.stl {file_name_base}.scad")
            tile_y+=1
        tile_x+=1
        

def main():
    # Quick usage: python image2scad.py input.jpg output.scad
    if len(sys.argv) < 3:
        print("Usage: python image2scad.py <input_image> <output_scad>")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2]

    # Example params - you can adjust or parse from command-line
    out_width = 120
    out_height = 95
    pixel_size = 7.0
    base_thickness = 0.6
    max_column_height = pixel_size



    image_to_scad(
        input_path=input_path,
        output_path=output_path,
        out_width=out_width,
        out_height=out_height,
        pixel_size=pixel_size,
        base_thickness=base_thickness,
        max_column_height=max_column_height
    )

    print(f"SCAD file written to {output_path}.")
    print(f"Next step: openscad -o output.stl {output_path}")

if __name__ == "__main__":
    main()
