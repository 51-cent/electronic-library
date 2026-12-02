import { Form } from 'antd'
import { useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { authErrorMessage } from './session'

export function useAuthForm(fields: readonly string[]) {
    const [form] = Form.useForm()
    const [submitting, setSubmitting] = useState(false)
    const [errorMessage, setErrorMessage] = useState('')
    const inFlight = useRef(false)

    async function submit(action: () => Promise<void>) {
        if (inFlight.current) return

        inFlight.current = true
        setSubmitting(true)
        setErrorMessage('')

        try {
            await action()
        } catch (error) {
            if (error instanceof ApiError) {
                if (error.code === 'username_conflict' && fields.includes('username')) {
                    form.setFields([{ name: 'username', errors: [error.message] }])
                    return
                }
                if (error.code === 'invalid_current_password' && fields.includes('old_password')) {
                    form.setFields([{ name: 'old_password', errors: [error.message] }])
                    return
                }

                const invalidFields = [...new Set(error.invalidFields)].filter((field) => fields.includes(field))
                if (invalidFields.length > 0) {
                    form.setFields(invalidFields.map((field) => ({
                        name: field,
                        errors: [field === 'email' ? 'Проверьте адрес электронной почты.' : 'Проверьте значение.'],
                    })))
                    return
                }
            }
            setErrorMessage(authErrorMessage(error))
        } finally {
            inFlight.current = false
            setSubmitting(false)
        }
    }

    return { form, submitting, errorMessage, submit }
}
