
import { useEffect, useState } from 'react'
import VoiceRecorder from './VoiceRecorder'
function ConfidenceBar({ label, score }) {
  const numericScore = Number(score)
  const safeScore = Number.isFinite(numericScore)
    ? Math.min(100, Math.max(0, numericScore))
    : 0

  return (
    <div className="mt-3">
      <div className="mb-1 flex justify-between gap-3 text-sm">
        <span className="text-gray-700">{label}</span>
        <span className="font-semibold text-gray-900">
          {safeScore.toFixed(2)}%
        </span>
      </div>

      <div className="h-2.5 overflow-hidden rounded-full bg-gray-200">
        <div
          className="h-full rounded-full bg-green-600 transition-all duration-500"
          style={{ width: `${safeScore}%` }}
        />
      </div>
    </div>
  )
}

function App() {
  const [selectedImage, setSelectedImage] = useState(null)
  const [uploadResult, setUploadResult] = useState(null)
  const [uploadError, setUploadError] = useState('')
  const [isUploading, setIsUploading] = useState(false)
  // Farmer browser session
const [sessionId, setSessionId] = useState('')

// Conversation history
const [conversations, setConversations] = useState([])
const [activeConversation, setActiveConversation] = useState(null)
const [chatMessages, setChatMessages] = useState([])
const [chatMessage, setChatMessage] = useState('')
const [isChatLoading, setIsChatLoading] = useState(false)
const [chatError, setChatError] = useState('')
const [isLoadingConversations, setIsLoadingConversations] = useState(false)

useEffect(() => {
  let storedSessionId = localStorage.getItem('agrisaathi_session_id')

  if (!storedSessionId) {
    storedSessionId = crypto.randomUUID()
    localStorage.setItem('agrisaathi_session_id', storedSessionId)
  }

  setSessionId(storedSessionId)
}, [])

useEffect(() => {
  if (!sessionId) return

  const fetchConversations = async () => {
    setIsLoadingConversations(true)

    try {
      const response = await fetch(
        `http://127.0.0.1:8000/api/conversations/${sessionId}`
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Failed to load conversations.')
      }

      setConversations(data.conversations || [])
    } catch (error) {
      console.error('Conversation loading error:', error)
    } finally {
      setIsLoadingConversations(false)
    }
  }

  fetchConversations()
}, [sessionId])

useEffect(() => {
    if (!selectedImage) return

    const imageUrl = URL.createObjectURL(selectedImage)

    return () => {
      URL.revokeObjectURL(imageUrl)
    }
  }, [selectedImage])

  const handleImageChange = (event) => {
    const file = event.target.files?.[0]

    setUploadResult(null)
    setUploadError('')

    if (!file) {
      setSelectedImage(null)
      return
    }

    if (!file.type.startsWith('image/')) {
      setSelectedImage(null)
      setUploadError('Please select a valid image file.')
      event.target.value = ''
      return
    }

    if (file.size > 10 * 1024 * 1024) {
      setSelectedImage(null)
      setUploadError('Image size must be less than 10 MB.')
      event.target.value = ''
      return
    }

    setSelectedImage(file)
  }

  const uploadPlantImage = async () => {
    if (!selectedImage) {
      setUploadError('Please select a plant image first.')
      return
    }

    setIsUploading(true)
    setUploadError('')
    setUploadResult(null)

    try {
      const formData = new FormData()
      formData.append('file', selectedImage)

      const response = await fetch(
        'http://127.0.0.1:8000/api/upload',
        {
          method: 'POST',
          body: formData,
        }
      )

      const data = await response.json()

      if (!response.ok) {
        const detail =
          typeof data.detail === 'string'
            ? data.detail
            : data.message

        throw new Error(detail || 'Image upload failed.')
      }

      setUploadResult(data)

// Create a conversation only after successful disease prediction
if (
  data.prediction_status === 'completed' &&
  data.crop_prediction &&
  data.disease_prediction
) {
  const crop =
    data.crop_prediction.label || data.crop_prediction.class

  const disease =
    data.disease_prediction.label || data.disease_prediction.class

  if (crop && disease && sessionId) {
    try {
      const conversationResponse = await fetch(
        'http://127.0.0.1:8000/api/conversations',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            session_id: sessionId,
            crop,
            disease,
          }),
        }
      )

      const conversationData = await conversationResponse.json()

      if (!conversationResponse.ok) {
        throw new Error(
          conversationData.detail || 'Conversation creation failed.'
        )
      }

      const newConversation = conversationData.conversation

      setActiveConversation(newConversation)
      setChatMessages([])

      setConversations((previous) => [
        {
          conversation_id: newConversation._id,
          crop: newConversation.crop,
          disease: newConversation.disease,
          created_at: newConversation.created_at,
          updated_at: newConversation.updated_at,
          message_count: 0,
        },
        ...previous,
      ])

      console.log('Conversation created:', newConversation._id)
    } catch (conversationError) {
      console.error('Conversation creation error:', conversationError)
    }
  }
}
    } catch (error) {
      setUploadError(
        error.message ||
          'Could not connect to the backend. Make sure FastAPI is running.'
      )
    } finally {
      setIsUploading(false)
    }
  }

const openConversation = async (conversationId) => {
  setChatError('')
  setChatMessages([])
  setActiveConversation(null)

  try {
    const response = await fetch(
      `http://127.0.0.1:8000/api/conversations/${sessionId}/${conversationId}`
    )

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.detail || 'Could not open conversation.')
    }

    setActiveConversation(data.conversation)
    setChatMessages(data.conversation.messages || [])
  } catch (error) {
    setChatError(error.message || 'Failed to load conversation.')
  }
}


const sendChatMessage = async () => {
  if (!chatMessage.trim() || !activeConversation || isChatLoading) {
    return
  }

  const question = chatMessage.trim()

  setChatMessage('')
  setChatError('')
  setIsChatLoading(true)

  // Show the farmer's question immediately
  setChatMessages((previous) => [
    ...previous,
    {
      role: 'user',
      content: question,
    },
  ])

  try {
    const response = await fetch(
      'http://127.0.0.1:8000/api/chat',
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          session_id: sessionId,
          conversation_id: activeConversation._id,
          crop: activeConversation.crop,
          disease: activeConversation.disease,
          message: question,
        }),
      }
    )

    const data = await response.json()

    if (!response.ok) {
      throw new Error(data.detail || 'Failed to get an answer.')
    }

    setChatMessages((previous) => [
      ...previous,
      {
        role: 'assistant',
        content: data.answer,
      },
    ])

    setConversations((previous) =>
      previous.map((conversation) =>
        conversation.conversation_id === activeConversation._id
          ? {
              ...conversation,
              message_count: conversation.message_count + 2,
              updated_at: new Date().toISOString(),
            }
          : conversation
      )
    )
  } catch (error) {
    setChatError(error.message || 'Could not send your message.')
  } finally {
    setIsChatLoading(false)
  }
}

  const removeImage = () => {
    setSelectedImage(null)
    setUploadResult(null)
    setUploadError('')

    const input = document.getElementById('plant-image')

    if (input) {
      input.value = ''
    }
  }

  const previewUrl = selectedImage
    ? URL.createObjectURL(selectedImage)
    : null

  const cropPrediction = uploadResult?.crop_prediction
  const diseasePrediction = uploadResult?.disease_prediction

  const diseaseScores = diseasePrediction?.scores
    ? Object.entries(diseasePrediction.scores).sort(
        (a, b) => Number(b[1]) - Number(a[1])
      )
    : []

  return (
    <div className="min-h-screen bg-gray-50 text-gray-800">
      {/* Navigation */}
      <nav className="border-b border-gray-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4">
          <a
            href="#home"
            className="text-2xl font-bold text-green-700"
          >
            AgriSaathi
          </a>

          <div className="flex items-center gap-5 text-sm font-medium">
            <a
              href="#home"
              className="transition hover:text-green-700"
            >
              Home
            </a>

            <a
              href="#detect"
              className="transition hover:text-green-700"
            >
              Disease Detection
            </a>

            <a
              href="#about"
              className="transition hover:text-green-700"
            >
              About
            </a>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <header
        id="home"
        className="bg-gradient-to-br from-green-800 via-green-700 to-emerald-600 text-white"
      >
        <div className="mx-auto grid max-w-7xl items-center gap-10 px-5 py-20 md:grid-cols-2 md:py-28">
          <div>
            <p className="mb-4 inline-block rounded-full bg-white/15 px-4 py-2 text-sm font-medium">
              AI-powered plant analysis
            </p>

            <h1 className="text-4xl font-extrabold leading-tight md:text-6xl">
              Grow healthier crops with AgriSaathi
            </h1>

            <p className="mt-6 max-w-xl text-lg leading-8 text-green-50">
              Upload a plant image to estimate its crop type
              and, when supported, identify possible leaf
              diseases using trained deep learning models.
            </p>

            <a
              href="#detect"
              className="mt-8 inline-block rounded-lg bg-white px-6 py-3 font-semibold text-green-800 shadow transition hover:bg-green-50"
            >
              Analyze a Plant
            </a>
          </div>

          <div className="rounded-3xl border border-white/20 bg-white/10 p-8 shadow-xl backdrop-blur-sm">
            <div className="text-6xl">🌱</div>

            <h2 className="mt-5 text-2xl font-bold">
              Smarter crop monitoring
            </h2>

            <p className="mt-3 leading-7 text-green-50">
              Our research prototype combines crop
              classification and crop-specific disease
              classification to provide preliminary results
              from uploaded images.
            </p>
          </div>
        </div>
      </header>

      {/* Upload Section */}
      <main
        id="detect"
        className="mx-auto max-w-5xl px-5 py-16"
      >
        <div className="mb-10 text-center">
          <p className="font-semibold uppercase tracking-wider text-green-700">
            Plant image analysis
          </p>

          <h2 className="mt-3 text-3xl font-bold text-gray-900 md:text-4xl">
            Detect Crop and Disease
          </h2>

          <p className="mx-auto mt-4 max-w-2xl leading-7 text-gray-600">
            Choose a clear image of a plant leaf. The model
            estimates the crop type and runs a disease
            classifier when one is available.
          </p>
        </div>

        <section className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm md:p-8">
          <label
            htmlFor="plant-image"
            className="block text-lg font-semibold text-gray-900"
          >
            Upload your plant image
          </label>

          <p className="mt-2 text-sm text-gray-500">
            Maximum upload size: 10 MB.
          </p>

          <input
            id="plant-image"
            type="file"
            accept="image/*"
            onChange={handleImageChange}
            className="mt-5 block w-full cursor-pointer rounded-lg border border-gray-300 bg-gray-50 text-sm text-gray-700 file:mr-4 file:border-0 file:bg-green-700 file:px-5 file:py-3 file:font-semibold file:text-white hover:file:bg-green-800"
          />

          {/* Image Preview */}
          {selectedImage && (
            <div className="mt-6 rounded-xl border border-gray-200 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-gray-900">
                    Selected image
                  </p>

                  <p className="mt-1 break-all text-sm text-gray-500">
                    {selectedImage.name}
                  </p>

                  <p className="mt-1 text-xs text-gray-500">
                    {(selectedImage.size / (1024 * 1024)).toFixed(2)} MB
                  </p>
                </div>

                <button
                  type="button"
                  onClick={removeImage}
                  disabled={isUploading}
                  className="rounded-lg border border-red-200 px-4 py-2 text-sm font-medium text-red-700 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Remove image
                </button>
              </div>

              {previewUrl && (
                <img
                  src={previewUrl}
                  alt="Selected plant leaf preview"
                  className="mx-auto mt-5 max-h-80 w-full rounded-lg object-contain"
                />
              )}
            </div>
          )}

          {/* Upload Error */}
          {uploadError && (
            <div
              role="alert"
              className="mt-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"
            >
              <strong>Error:</strong> {uploadError}
            </div>
          )}

          <button
            type="button"
            onClick={uploadPlantImage}
            disabled={!selectedImage || isUploading}
            className="mt-6 w-full rounded-lg bg-green-700 px-6 py-3 font-semibold text-white transition hover:bg-green-800 disabled:cursor-not-allowed disabled:bg-gray-400"
          >
            {isUploading
              ? 'Analyzing image...'
              : 'Upload and Analyze'}
          </button>

          {isUploading && (
            <p className="mt-3 text-center text-sm text-gray-500">
              Running crop and disease classification. Please wait.
            </p>
          )}

          {/* Analysis Results */}
          {uploadResult && (
            <div className="mt-8 border-t border-gray-200 pt-7">
              <h3 className="text-2xl font-bold text-gray-900">
                Analysis Results
              </h3>

              <p className="mt-2 text-sm text-gray-500">
                {uploadResult.message ||
                  'The backend processed your image.'}
              </p>

              {/* Image Metadata */}
              <div className="mt-5 grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    File name
                  </p>

                  <p className="mt-1 break-all font-semibold text-gray-800">
                    {uploadResult.filename || selectedImage?.name || 'N/A'}
                  </p>
                </div>

                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    Image format
                  </p>

                  <p className="mt-1 font-semibold text-gray-800">
                    {uploadResult.format || 'N/A'}
                  </p>
                </div>

                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    Image dimensions
                  </p>

                  <p className="mt-1 font-semibold text-gray-800">
                    {uploadResult.width && uploadResult.height
                      ? `${uploadResult.width} × ${uploadResult.height}`
                      : 'N/A'}
                  </p>
                </div>
              </div>

              {/* Crop Prediction — shown for ALL crops */}
              {cropPrediction && (
                <div className="mt-6 rounded-xl border border-green-200 bg-green-50 p-5">
                  <p className="text-sm font-semibold uppercase tracking-wide text-green-700">
                    Predicted Crop
                  </p>

                  <h4 className="mt-2 text-2xl font-bold text-green-900">
                    {cropPrediction.label || cropPrediction.class || 'Unknown'}
                  </h4>

                  {cropPrediction.confidence !== undefined &&
                    cropPrediction.confidence !== null && (
                      <ConfidenceBar
                        label="Crop confidence"
                        score={cropPrediction.confidence}
                      />
                    )}

                  <p className="mt-3 text-xs leading-5 text-green-800">
                    This is the crop detector's estimate, not a
                    guarantee that the crop has been identified correctly.
                  </p>
                </div>
              )}

              {/* Disease Prediction — supported crops */}
              {uploadResult.prediction_status === 'completed' &&
                diseasePrediction && (
                  <div className="mt-5 space-y-5">
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-5">
                      <p className="text-sm font-semibold uppercase tracking-wide text-amber-700">
                        Predicted Disease
                      </p>

                      <h4 className="mt-2 text-2xl font-bold text-gray-900">
                        {diseasePrediction.label ||
                          diseasePrediction.class ||
                          'Unknown'}
                      </h4>

                      {diseasePrediction.confidence !== undefined &&
                        diseasePrediction.confidence !== null && (
                          <ConfidenceBar
                            label="Disease confidence"
                            score={diseasePrediction.confidence}
                          />
                        )}
                    </div>

                    {/* Disease Class Scores */}
                    {diseaseScores.length > 0 && (
                      <div className="rounded-xl border border-gray-200 bg-white p-5">
                        <h4 className="text-lg font-bold text-gray-800">
                          Disease Class Scores
                        </h4>

                        <p className="mt-1 text-sm text-gray-500">
                          Scores produced by the disease classification model.
                        </p>

                        {diseaseScores.map(([label, score]) => (
                          <ConfidenceBar
                            key={label}
                            label={label}
                            score={score}
                          />
                        ))}
                      </div>
                    )}
                  </div>
                )}

              {/* Unsupported Crop — confidence still visible above */}
              {uploadResult.prediction_status === 'unsupported_crop' && (
                <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-5">
                  <h4 className="font-bold text-amber-900">
                    Disease prediction unavailable
                  </h4>

                  <p className="mt-2 text-sm leading-6 text-amber-800">
                    The predicted crop is not currently supported
                    by a connected disease classifier.
                  </p>

                  <p className="mt-2 text-sm text-amber-800">
                    Predicted crop:{' '}
                    <strong>
                      {cropPrediction?.label ||
                        cropPrediction?.class ||
                        'Unknown'}
                    </strong>
                  </p>

                  <p className="mt-2 text-sm text-amber-800">
                    The system skipped disease classification rather
                    than applying an unrelated crop model.
                  </p>
                </div>
              )}

              {/* Unexpected API Response */}
              {uploadResult.prediction_status !== 'completed' &&
                uploadResult.prediction_status !== 'unsupported_crop' && (
                  <div className="mt-5 rounded-lg border border-gray-200 bg-gray-50 p-4 text-sm text-gray-700">
                    <strong>Prediction status:</strong>{' '}
                    {uploadResult.prediction_status || 'Not provided'}.
                    The response did not contain a recognized prediction
                    status. Check the backend response for details.
                  </div>
                )}

              {/* Disclaimer */}
              <p className="mt-6 rounded-lg bg-blue-50 p-4 text-sm leading-6 text-blue-900">
                <strong>Important:</strong>{' '}
                {uploadResult.notice ||
                  'Predictions are model estimates, not confirmed diagnoses.'}{' '}
                Model confidence does not guarantee that a prediction
                is correct. Image quality, lighting, crop variety, and
                differences between training and real-world images
                can affect performance. For important crop-treatment
                decisions, consult a qualified agricultural expert.
              </p>
            </div>
          )}
        </section>
      </main>

      {/* Farmer Chat and Conversation History */}
      <section id="farmer-chat" className="bg-green-50 py-16">
        <div className="mx-auto max-w-5xl px-5">
          <div className="mb-8 text-center">
            <p className="font-semibold uppercase tracking-wider text-green-700">
              Your farming assistant
            </p>
            <h2 className="mt-3 text-3xl font-bold text-gray-900">
              Farmer Chat
            </h2>
            <p className="mt-3 text-gray-600">
              Ask questions about the disease detected in your plant.
            </p>
          </div>

          {/* Conversation History */}
          <div className="mb-8 rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
            <h3 className="text-xl font-bold text-gray-900">
              Previous Conversations
            </h3>

            {isLoadingConversations && (
              <p className="mt-4 text-sm text-gray-500">
                Loading conversations...
              </p>
            )}

            {!isLoadingConversations && conversations.length === 0 && (
              <p className="mt-4 text-sm text-gray-500">
                No conversations yet. Upload a plant image to start.
              </p>
            )}

            <div className="mt-4 space-y-3">
              {conversations.map((conversation) => (
                <button
                  key={conversation.conversation_id}
                  type="button"
                  onClick={() =>
                    openConversation(conversation.conversation_id)
                  }
                  className={`w-full rounded-lg border p-4 text-left transition hover:border-green-500 hover:bg-green-50 ${
                    activeConversation?._id === conversation.conversation_id
                      ? 'border-green-600 bg-green-50'
                      : 'border-gray-200 bg-white'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold text-gray-900">
                        {conversation.crop} — {conversation.disease}
                      </p>
                      <p className="mt-1 text-sm text-gray-500">
                        {conversation.message_count || 0} messages
                      </p>
                    </div>
                    <span className="text-sm font-medium text-green-700">
                      Open chat →
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Active Chat */}
          {activeConversation && (
            <div className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
              <div className="border-b border-gray-200 pb-4">
                <h3 className="text-xl font-bold text-gray-900">
                  {activeConversation.crop} — {activeConversation.disease}
                </h3>
                <p className="mt-1 text-sm text-gray-500">
                  Ask your agricultural questions in Telugu or English.
                </p>
              </div>

              {/* Messages */}
              <div className="my-6 max-h-96 space-y-4 overflow-y-auto">
                {chatMessages.length === 0 && (
                  <p className="rounded-lg bg-gray-50 p-4 text-center text-sm text-gray-500">
                    Start by asking a question about this disease.
                  </p>
                )}

                {chatMessages.map((message, index) => (
                  <div
                    key={`${index}-${message.role}`}
                    className={`flex ${
                      message.role === 'user'
                        ? 'justify-end'
                        : 'justify-start'
                    }`}
                  >
                    <div
                      className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-4 py-3 text-sm leading-6 ${
                        message.role === 'user'
                          ? 'bg-green-700 text-white'
                          : 'bg-gray-100 text-gray-800'
                      }`}
                    >
                      <p className="mb-1 text-xs font-semibold opacity-75">
                        {message.role === 'user' ? 'You' : 'AgriSaathi'}
                      </p>
                      {message.content}
                    </div>
                  </div>
                ))}

                {isChatLoading && (
                  <div className="text-sm text-gray-500">
                    AgriSaathi is preparing an answer...
                  </div>
                )}
              </div>

              {/* Chat Error */}
              {chatError && (
                <div
                  role="alert"
                  className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
                >
                  {chatError}
                </div>
              )}

              {/* Message Input */}
              <div className="border-t border-gray-200 pt-4">
                <textarea
                  value={chatMessage}
                  onChange={(event) => setChatMessage(event.target.value)}
                  placeholder="Ask your question in Telugu or English..."
                  rows={3}
                  maxLength={1000}
                  disabled={isChatLoading}
                  className="w-full rounded-lg border border-gray-300 p-3 text-sm outline-none focus:border-green-600 focus:ring-2 focus:ring-green-100 disabled:bg-gray-100"
                />

                <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs text-gray-500">
                    {chatMessage.length}/1000 characters
                  </p>

                  <button
                    type="button"
                    onClick={sendChatMessage}
                    disabled={!chatMessage.trim() || isChatLoading}
                    className="rounded-lg bg-green-700 px-6 py-3 font-semibold text-white transition hover:bg-green-800 disabled:cursor-not-allowed disabled:bg-gray-400"
                  >
                    {isChatLoading ? 'Sending...' : 'Send Message'}
                  </button>
                </div>
                  <div className="mt-3 flex justify-end">
                  <VoiceRecorder
                    sessionId={sessionId}
                    conversation={activeConversation}
                    disabled={isChatLoading}
                    onVoiceStart={() => {
                      setChatError('')
                      setIsChatLoading(true)
                    }}
                    onVoiceAnswer={(data) => {
                      setChatMessages((previous) => [
                        ...previous,
                        { role: 'user', content: data.transcribed_question },
                        { role: 'assistant', content: data.answer },
                      ])
                      setIsChatLoading(false)
                    }}
                    onVoiceError={(message) => {
                      setChatError(message)
                      setIsChatLoading(false)
                    }}
                  />
                </div>
              </div>
            </div>
          )}

          {!activeConversation && conversations.length > 0 && (
            <p className="text-center text-sm text-gray-600">
              Select a conversation above to continue chatting.
            </p>
          )}
        </div>
      </section>

      {/* About */}
      <section id="about" className="bg-white py-16">
        <div className="mx-auto max-w-5xl px-5">
          <div className="text-center">
            <p className="font-semibold uppercase tracking-wider text-green-700">
              About the project
            </p>

            <h2 className="mt-3 text-3xl font-bold text-gray-900">
              Supporting smarter agriculture
            </h2>
          </div>

          <div className="mt-8 grid gap-6 md:grid-cols-3">
            <article className="rounded-xl border border-gray-200 p-6">
              <div className="text-3xl">🌾</div>

              <h3 className="mt-4 text-lg font-bold">
                Crop Classification
              </h3>

              <p className="mt-2 text-sm leading-6 text-gray-600">
                Estimates the crop category represented in an
                uploaded plant image.
              </p>
            </article>

            <article className="rounded-xl border border-gray-200 p-6">
              <div className="text-3xl">🔬</div>

              <h3 className="mt-4 text-lg font-bold">
                Disease Classification
              </h3>

              <p className="mt-2 text-sm leading-6 text-gray-600">
                Uses a crop-specific model to estimate the most
                likely supported disease class.
              </p>
            </article>

            <article className="rounded-xl border border-gray-200 p-6">
              <div className="text-3xl">📊</div>

              <h3 className="mt-4 text-lg font-bold">
                Prediction Scores
              </h3>

              <p className="mt-2 text-sm leading-6 text-gray-600">
                Displays model confidence scores to help users
                inspect the model's output.
              </p>
            </article>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-gray-900 px-5 py-8 text-center text-sm text-gray-300">
        <p className="font-semibold text-white">
          AgriSaathi
        </p>

        <p className="mt-2">
          An AI-assisted plant analysis research prototype.
        </p>

        <p className="mt-2 text-gray-400">
          Predictions are estimates and should not replace
          expert agricultural advice.
        </p>
      </footer>
    </div>
  )
}

export default App
