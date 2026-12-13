
const openModal = document.getElementById("openModal");
const captureModal = document.getElementById("captureModal");
const cameraModal = document.getElementById("cameraModal");

const closeModal = document.getElementById("closeModal");
const cancelModal = document.getElementById("cancelModal");

const cameraOption = document.getElementById("cameraOption");
const fileOption = document.getElementById("fileOption");

const fileInput = document.getElementById("fileInput");

const video = document.getElementById("video");
const canvas = document.getElementById("canvas");
const takePhoto = document.getElementById("takePhoto");

const statusPanel = document.getElementById("statusPanel");
const results = document.getElementById("results");

const originalImage = document.getElementById("originalImage");
const contourImage = document.getElementById("contourImage");
const correctedImage = document.getElementById("correctedImage");

let cameraStream = null;


// ABRIR VENTANA PRINCIPAL

openModal.addEventListener("click", () => {
    captureModal.style.display = "flex";
});


// CERRAR VENTANA

function closeSelection() {
    captureModal.style.display = "none";
}

closeModal.addEventListener("click", closeSelection);
cancelModal.addEventListener("click", closeSelection);


// OPCIÓN CÁMARA

cameraOption.addEventListener("click", async () => {

    closeSelection();
    cameraModal.style.display = "flex";

    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: {
                facingMode: { ideal: "environment" }
            },
            audio: false
        });

        video.srcObject = cameraStream;

    } catch (error) {
        alert("No se pudo acceder a la cámara.");
        cameraModal.style.display = "none";
    }

});


// DETENER CÁMARA

function stopCamera() {

    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }

    video.srcObject = null;
}

function closeCameraModal() {
    stopCamera();
    cameraModal.style.display = "none";
}

document.getElementById("closeCamera")
    .addEventListener("click", closeCameraModal);


// TOMAR FOTOGRAFÍA

takePhoto.addEventListener("click", async () => {

    if (!video.videoWidth) {
        alert("La cámara todavía no está lista.");
        return;
    }

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const context = canvas.getContext("2d");

    context.drawImage(
        video,
        0,
        0,
        canvas.width,
        canvas.height
    );

    canvas.toBlob(async (blob) => {

        if (!blob) {
            alert("No se pudo capturar la imagen.");
            return;
        }

        closeCameraModal();

        await sendImage(blob);

    }, "image/jpeg", 0.95);

});


// OPCIÓN ARCHIVO

fileOption.addEventListener("click", () => {
    closeSelection();
    fileInput.click();
});


// CARGAR IMAGEN

fileInput.addEventListener("change", async () => {

    const file = fileInput.files[0];

    if (!file) return;

    if (!file.type.startsWith("image/")) {
        alert("Selecciona un archivo de imagen.");
        fileInput.value = "";
        return;
    }

    await sendImage(file);

    fileInput.value = "";

});


// MOSTRAR RESULTADOS

function displayResults(original, result) {

    // Imagen original
    originalImage.src = URL.createObjectURL(original);

    // Imagen con el contorno detectado
    contourImage.src = result.contour_image;

    // Imagen rectificada
    correctedImage.src = result.image;

    // Mostrar panel
    results.hidden = false;

    statusPanel.textContent =
        "Documento detectado y rectificado correctamente.";

    statusPanel.className = "status-panel success";
}


// ENVIAR IMAGEN AL BACKEND

async function sendImage(image) {

    statusPanel.textContent = "Procesando documento con OpenCV...";
    statusPanel.className = "status-panel processing";

    results.hidden = true;

    const formData = new FormData();

    formData.append("document", image, "cedula.jpg");

    try {

        const response = await fetch("/process", {
            method: "POST",
            body: formData
        });

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(
                result.error || "No se pudo procesar el documento."
            );
        }

        displayResults(image, result);

    } catch (error) {

        statusPanel.textContent = error.message;
        statusPanel.className = "status-panel error";

        results.hidden = true;

    }
}
