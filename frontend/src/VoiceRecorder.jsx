import { useRef, useState } from 'react'

const API_BASE = 'http://127.0.0.1:8000'

// Pick a file extension that matches the browser's recording format
function getAudioExtension(mimeType) {
  if (mimeType.includes('ogg')) return '.ogg'
  if (mimeType.includes('mp4')) return '.m4a'
  return '.webm'
}

function VoiceRecorder({
  sessionId,
  conversation,
  disabled,
  onVoiceStart,
  onVoiceAnswer,
  onVoiceError,
}) {
  const [isRecording, setIsRecording] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)

  const mediaRecorderRef = useRef(null)
  const chunksRef = useRef([])

  // Send the recorded audio to the backend and play the spoken answer
  const sendVoice = async (audioBlob) => {
    setIsProcessing(true)
    onVoiceStart()

    try {
      const formData = new FormData()
      formData.append('session_id', sessionId)
      formData.append('conversation_id', conversation._id)
      formData.append('crop', conversation.crop)
      formData.append('disease', conversation.disease)
      formData.append(
        'audio',
        audioBlob,
        `question${getAudioExtension(audioBlob.type)}`
      )

      const response = await fetch(`${API_BASE}/api/voice-chat`, {
        method: 'POST',
        body: formData,
      })

      const data = await response.json()

      if (!response.ok) {
        const detail =
          typeof data.detail === 'string' ? data.detail : 'Voice question failed.'
        throw new Error(detail)
      }

      onVoiceAnswer(data)

      if (data.answer_audio_base64) {
        const answerAudio = new Audio(
          `data:audio/wav;base64,${data.answer_audio_base64}`
        )
        answerAudio.play().catch(() => {})
      }
    } catch (error) {
      onVoiceError(error.message || 'Could not send your voice question.')
    } finally {
      setIsProcessing(false)
    }
  }

  const startRecording = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)

      chunksRef.current = []

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data)
        }
      }

      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop())   // turn the mic off

        const audioBlob = new Blob(chunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        })

        sendVoice(audioBlob)
      }

      mediaRecorderRef.current = recorder
      recorder.start()
      setIsRecording(true)
    } catch {
      onVoiceError('Microphone permission was denied or no microphone was found.')
    }
  }

  const stopRecording = () => {
    mediaRecorderRef.current?.stop()
    setIsRecording(false)
  }

  return (
    <button
      type="button"
      onClick={isRecording ? stopRecording : startRecording}
      disabled={(disabled || isProcessing) && !isRecording}
      className={`rounded-lg px-6 py-3 font-semibold text-white transition disabled:cursor-not-allowed disabled:bg-gray-400 ${
        isRecording
          ? 'bg-red-600 hover:bg-red-700'
          : 'bg-blue-600 hover:bg-blue-700'
      }`}
    >
      {isRecording
        ? '⏹ Stop and Send'
        : isProcessing
          ? 'Listening...'
          : '🎤 Speak in Telugu'}
    </button>
  )
}

export default VoiceRecorder