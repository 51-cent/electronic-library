import { Alert, Button, Collapse, Form, Input, InputNumber, Select, Typography } from 'antd'
import { useQuery } from '@tanstack/react-query'
import { getAuthors, getCategories } from './api'
import { dateValue } from './searchParams'
import type { CatalogFilters as Filters } from './searchParams'

const yearRule = { type: 'integer', min: 1, max: 9999, message: 'Введите год от 1 до 9999.' } as const
const dateRule = {
    validator(_: unknown, value?: string) {
        return !value || dateValue(value)
            ? Promise.resolve()
            : Promise.reject(new Error('Укажите календарную дату.'))
    },
}

interface CatalogFiltersProps {
    filters: Filters
    onApply: (filters: Filters) => void
    onReset: () => void
}

export function CatalogFilters({ filters, onApply, onReset }: CatalogFiltersProps) {
    const [form] = Form.useForm<Filters>()
    const authors = useQuery({
        queryKey: ['authors', 'directory'],
        queryFn: ({ signal }) => getAuthors(signal),
    })
    const categories = useQuery({
        queryKey: ['categories', 'directory'],
        queryFn: ({ signal }) => getCategories(signal),
    })
    const duplicateNames = new Set<string>()
    const names = new Set<string>()
    authors.data?.forEach(({ full_name: name }) => {
        if (names.has(name)) duplicateNames.add(name)
        names.add(name)
    })
    const authorOptions = authors.data?.map((author) => ({
        value: author.id,
        label: duplicateNames.has(author.full_name)
            ? `${author.full_name} · №${author.id}`
            : author.full_name,
    }))
    const categoryOptions = categories.data?.map(({ id, name }) => ({ value: id, label: name }))
    const hasDates = [
        filters.year_from, filters.year_to, filters.created_from, filters.created_to,
    ].some(Boolean)

    return (
        <Form
            form={form}
            name="catalog"
            layout="vertical"
            initialValues={filters}
            onFinish={onApply}
            className="catalog-filters"
        >
            <section className="catalog-hero" aria-labelledby="catalog-heading">
                <div className="catalog-hero__content">
                    <Typography.Title level={1} id="catalog-heading" className="catalog-hero__title">
                        Каталог книг
                    </Typography.Title>
                    <div className="catalog-hero__search">
                        <Form.Item name="q" className="catalog-hero__field">
                            <Input
                                allowClear
                                aria-label="Поиск по каталогу"
                                placeholder="Книга, автор, категория"
                                maxLength={256}
                            />
                        </Form.Item>
                        <Button htmlType="submit" type="primary">Найти</Button>
                    </div>
                </div>
                <div className="catalog-hero__image" />
            </section>

            <section className="catalog-filters__panel" aria-label="Фильтры каталога">
                <div className="catalog-filters__row">
                    <Form.Item name="author_id" label="Автор">
                        <Select
                            allowClear
                            showSearch={{ optionFilterProp: 'label' }}
                            options={authorOptions}
                            placeholder="Все авторы"
                            loading={authors.isPending}
                            disabled={authors.isPending || authors.isError}
                        />
                    </Form.Item>
                    <Form.Item name="category_id" label="Категория">
                        <Select
                            allowClear
                            showSearch={{ optionFilterProp: 'label' }}
                            options={categoryOptions}
                            placeholder="Все категории"
                            loading={categories.isPending}
                            disabled={categories.isPending || categories.isError}
                        />
                    </Form.Item>
                    <div className="catalog-filters__actions">
                        <Button type="primary" htmlType="submit">Применить</Button>
                        <Button
                            type="default"
                            onClick={() => {
                                form.resetFields()
                                onReset()
                            }}
                        >
                            Сбросить
                        </Button>
                    </div>
                </div>
                {(authors.isError || categories.isError) && (
                    <Alert
                        type="warning"
                        showIcon
                        title="Не удалось загрузить все справочники"
                        action={(
                            <Button
                                size="small"
                                onClick={() => {
                                    if (authors.isError) void authors.refetch()
                                    if (categories.isError) void categories.refetch()
                                }}
                            >
                                Повторить
                            </Button>
                        )}
                    />
                )}
                <Collapse
                    ghost
                    className="catalog-filters__advanced"
                    defaultActiveKey={hasDates ? ['dates'] : []}
                    items={[{
                        key: 'dates',
                        label: 'Год издания и дата добавления',
                        forceRender: true,
                        children: (
                            <div className="catalog-filters__dates">
                                <Form.Item name="year_from" label="Год издания от" rules={[yearRule]}>
                                    <InputNumber min={1} max={9999} precision={0} placeholder="Любой" />
                                </Form.Item>
                                <Form.Item
                                    name="year_to"
                                    label="Год издания до"
                                    dependencies={['year_from']}
                                    rules={[
                                        yearRule,
                                        ({ getFieldValue }) => ({
                                            validator(_, value?: number) {
                                                const from = getFieldValue('year_from')
                                                return value && from && value < from
                                                    ? Promise.reject(new Error('Укажите год не раньше начала диапазона.'))
                                                    : Promise.resolve()
                                            },
                                        }),
                                    ]}
                                >
                                    <InputNumber min={1} max={9999} precision={0} placeholder="Любой" />
                                </Form.Item>
                                <Form.Item name="created_from" label="Добавлена с даты (UTC)" rules={[dateRule]}>
                                    <Input type="date" min="0001-01-01" max="9999-12-31" />
                                </Form.Item>
                                <Form.Item
                                    name="created_to"
                                    label="Добавлена раньше даты (UTC)"
                                    dependencies={['created_from']}
                                    rules={[
                                        dateRule,
                                        ({ getFieldValue }) => ({
                                            validator(_, value?: string) {
                                                const from = getFieldValue('created_from')
                                                return value && from && value <= from
                                                    ? Promise.reject(new Error('Укажите дату позже начала диапазона.'))
                                                    : Promise.resolve()
                                            },
                                        }),
                                    ]}
                                >
                                    <Input type="date" min="0001-01-01" max="9999-12-31" />
                                </Form.Item>
                            </div>
                        ),
                    }]}
                />
            </section>
        </Form>
    )
}
