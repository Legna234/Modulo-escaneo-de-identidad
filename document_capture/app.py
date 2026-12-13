
from flask import Flask, render_template, request, jsonify
import cv2
import numpy as np
import os
import base64
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

ORIGINAL_DIR = "captures/original"
PROCESSED_DIR = "captures/processed"

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

os.makedirs(ORIGINAL_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def order_points(points):
    """Ordena las cuatro esquinas: superior izquierda,
    superior derecha, inferior derecha e inferior izquierda."""

    points = np.array(points, dtype="float32")

    ordered = np.zeros((4, 2), dtype="float32")

    sums = points.sum(axis=1)
    differences = np.diff(points, axis=1)

    ordered[0] = points[np.argmin(sums)]
    ordered[2] = points[np.argmax(sums)]
    ordered[1] = points[np.argmin(differences)]
    ordered[3] = points[np.argmax(differences)]

    return ordered


def detect_document(image):
    """Detecta el contorno rectangular y corrige la perspectiva."""

    original = image.copy()

    # Reducir tamaño para facilitar el procesamiento
    height, width = image.shape[:2]
    scale = min(1.0, 1200 / max(height, width))

    if scale < 1:
        image = cv2.resize(
            image,
            None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_AREA
        )

    # Convertir a escala de grises
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Reducir ruido
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)

    # Detectar bordes
    edges = cv2.Canny(blurred, 50, 150)

    # Unir pequeños segmentos de bordes
    kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (5, 5)
    )

    edges = cv2.morphologyEx(
        edges, cv2.MORPH_CLOSE, kernel
    )

    # Buscar contornos externos
    contours, _ = cv2.findContours(
        edges,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    contours = sorted(
        contours,
        key=cv2.contourArea,
        reverse=True
    )

    document = None

    # Buscar un contorno de cuatro esquinas
    for contour in contours[:20]:

        perimeter = cv2.arcLength(contour, True)

        approximation = cv2.approxPolyDP(
            contour,
            0.02 * perimeter,
            True
        )

        if len(approximation) == 4:
            area = cv2.contourArea(approximation)
            image_area = image.shape[0] * image.shape[1]

            if area > image_area * 0.05:
                document = approximation.reshape(4, 2)
                break

    if document is None:
        return None, None, None

    # Dibujar el contorno sobre la imagen de trabajo
    contour_image = image.copy()

    cv2.polylines(
        contour_image,
        [document.astype(np.int32)],
        True,
        (0, 255, 0),
        4
    )

    # Ordenar las esquinas
    rect = order_points(document)

    top_left, top_right, bottom_right, bottom_left = rect

    # Calcular dimensiones del documento rectificado
    width_a = np.linalg.norm(bottom_right - bottom_left)
    width_b = np.linalg.norm(top_right - top_left)

    height_a = np.linalg.norm(top_right - bottom_right)
    height_b = np.linalg.norm(top_left - bottom_left)

    max_width = max(int(width_a), int(width_b))
    max_height = max(int(height_a), int(height_b))

    if max_width < 100 or max_height < 60:
        return None, None, None

    # Coordenadas del documento frontal
    destination = np.array([
        [0, 0],
        [max_width - 1, 0],
        [max_width - 1, max_height - 1],
        [0, max_height - 1]
    ], dtype="float32")

    # Calcular transformación de perspectiva
    matrix = cv2.getPerspectiveTransform(rect, destination)

    # Aplicar transformación a la imagen de trabajo
    corrected = cv2.warpPerspective(
        image,
        matrix,
        (max_width, max_height)
    )

    return contour_image, corrected, rect


def image_to_base64(image):
    success, encoded = cv2.imencode(".jpg", image)

    if not success:
        return None

    return base64.b64encode(
        encoded.tobytes()
    ).decode("utf-8")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/process", methods=["POST"])
def process_document():

    try:
        if "document" not in request.files:
            return jsonify({
                "error": "No se recibió ningún documento."
            }), 400

        file = request.files["document"]

        if file.filename == "":
            return jsonify({
                "error": "No se seleccionó ningún archivo."
            }), 400

        if not allowed_file(file.filename):
            return jsonify({
                "error": "Formato de archivo no permitido."
            }), 400

        image_bytes = file.read()

        image_array = np.frombuffer(
            image_bytes,
            dtype=np.uint8
        )

        image = cv2.imdecode(
            image_array,
            cv2.IMREAD_COLOR
        )

        if image is None:
            return jsonify({
                "error": "No se pudo interpretar la imagen."
            }), 400

        height, width = image.shape[:2]

        if width < 300 or height < 200:
            return jsonify({
                "error": "La imagen tiene una resolución insuficiente."
            }), 400

        # Guardar imagen original
        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        safe_name = secure_filename(file.filename)
        extension = safe_name.rsplit(".", 1)[1].lower()

        filename = f"cedula_{timestamp}.{extension}"

        original_path = os.path.join(
            ORIGINAL_DIR, filename
        )

        cv2.imwrite(original_path, image)

        # Detectar y rectificar documento
        contour_image, corrected, corners = detect_document(image)

        if corrected is None:
            return jsonify({
                "success": False,
                "error": (
                    "No se pudo detectar la cédula. "
                    "Intenta con una imagen más clara y "
                    "con el documento completo visible."
                )
            }), 422

        # Guardar resultados procesados
        contour_path = os.path.join(
            PROCESSED_DIR,
            f"contorno_{timestamp}.jpg"
        )

        corrected_path = os.path.join(
            PROCESSED_DIR,
            f"rectificada_{timestamp}.jpg"
        )

        cv2.imwrite(contour_path, contour_image)
        cv2.imwrite(corrected_path, corrected)

        # Convertir imágenes para mostrarlas en el navegador
        contour_base64 = image_to_base64(contour_image)
        corrected_base64 = image_to_base64(corrected)

        return jsonify({
            "success": True,
            "message": "Cédula detectada y rectificada correctamente.",
            "filename": filename,
            "width": width,
            "height": height,
            "contour_image": (
                f"data:image/jpeg;base64,{contour_base64}"
            ),
            "image": (
                f"data:image/jpeg;base64,{corrected_base64}"
            )
        }), 200

    except Exception:
        app.logger.exception("Error procesando documento")

        return jsonify({
            "error": "Ocurrió un error interno al procesar la imagen."
        }), 500


@app.errorhandler(413)
def file_too_large(error):
    return jsonify({
        "error": "El archivo supera el límite de 10 MB."
    }), 413


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )
