-- Consultas comuns a SQLite e MySQL. Valores monetarios permanecem em centavos.

-- Resumo do estado acumulado do warehouse.
SELECT COUNT(*) AS vendas,
       SUM(quantidade) AS unidades,
       SUM(valor_total_centavos) AS receita_centavos
FROM vendas;

-- Receita e unidades por produto.
SELECT produto,
       COUNT(*) AS vendas,
       SUM(quantidade) AS unidades,
       SUM(valor_total_centavos) AS receita_centavos
FROM vendas
GROUP BY produto
ORDER BY receita_centavos DESC, produto;

-- Recorte temporal com intervalo de datas explicito.
SELECT data_venda,
       COUNT(*) AS vendas,
       SUM(valor_total_centavos) AS receita_centavos
FROM vendas
WHERE data_venda BETWEEN '2026-01-01' AND '2026-01-31'
GROUP BY data_venda
ORDER BY data_venda;
